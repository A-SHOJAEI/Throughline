"""D3 — data protection & tenancy: HTTPS enforcement, tenant data export + erasure (right-to-erasure /
retention), and a cross-tenant isolation sweep over the live route table. (DB row-level-security +
persisted retention land with Track B durable persistence — see BLOCKERS.md.)"""
from __future__ import annotations

import datetime as dt
import sys
import uuid

import jwt
from fastapi.testclient import TestClient

sys.path.insert(0, "tests")
from api import _api  # noqa: E402

from scheduling_platform import api  # noqa: E402
from scheduling_platform import models as M  # noqa: E402

EPOCH = dt.date(2026, 6, 1)


def _mint(role, *, tenant=None, sub="u", projects=()):
    claims = {"sub": sub, "role": role, "projects": [str(p) for p in projects]}
    if tenant is not None:
        claims["tenant"] = tenant
    return {"Authorization": f"Bearer {jwt.encode(claims, _api.TEST_SECRET, algorithm='HS256')}"}


def _mt_store():
    """A two-tenant store: 'acme' and 'globex', each with a project + baseline + audit row."""
    store = api.InMemoryStore()
    pa = M.Project(id=uuid.uuid4(), name="Acme Tower", data_date=EPOCH, status="active", tenant_id="acme")
    pb = M.Project(id=uuid.uuid4(), name="Globex Plant", data_date=EPOCH, status="active", tenant_id="globex")
    store.add_project(pa)
    store.add_project(pb)
    store.add_baseline(pa.id, status="approved", snapshot={"activities": []})
    store.add_baseline(pb.id, status="approved", snapshot={"activities": []})
    store.record_audit(actor="ua", tenant="acme", action="x", entity_type="project", entity_id=str(pa.id))
    store.record_audit(actor="ub", tenant="globex", action="y", entity_type="project", entity_id=str(pb.id))
    return store, pa, pb


def _app(store=None, **kw):
    store = store if store is not None else _api.seeded()[0]
    return TestClient(api.create_app(store=store, executor=_api.stub_executor,
                                     jwt_secret=_api.TEST_SECRET, **kw))


# --------------------------------------------------------------------------- HTTPS enforcement
def test_require_https_refuses_plaintext():
    client = _app(require_https=True)
    h = _mint("owner")
    assert client.get("/projects", headers={**h, "X-Forwarded-Proto": "http"}).status_code == 400
    assert client.get("/projects", headers={**h, "X-Forwarded-Proto": "https"}).status_code == 200
    # probes are exempt even over http (k8s/compose health checks)
    assert client.get("/healthz", headers={"X-Forwarded-Proto": "http"}).status_code == 200


def test_https_not_enforced_by_default():
    client = _app()
    assert client.get("/projects", headers={**_mint("owner"), "X-Forwarded-Proto": "http"}).status_code == 200


# --------------------------------------------------------------------------- tenant export
def test_tenant_export_is_scoped_to_caller_tenant():
    store, pa, pb = _mt_store()
    client = _app(store=store)
    bundle = client.get("/tenant/export", headers=_mint("owner", tenant="acme")).json()
    names = [p["name"] for p in bundle["projects"]]
    assert "Acme Tower" in names and "Globex Plant" not in names
    assert all(e["tenant"] == "acme" for e in bundle["audit"])
    assert any(b for b in bundle["baselines"])               # acme's baseline present


def test_tenant_export_requires_privileged_role():
    store, pa, pb = _mt_store()
    client = _app(store=store)
    assert client.get("/tenant/export", headers=_mint("controls", tenant="acme")).status_code == 403


# --------------------------------------------------------------------------- tenant erasure
def test_tenant_erasure_purges_only_that_tenant():
    store, pa, pb = _mt_store()
    client = _app(store=store)
    r = client.post("/tenant/erasure", json={"confirm_tenant": "acme"},
                    headers=_mint("owner", tenant="acme"))
    assert r.status_code == 200 and r.json()["projects"] >= 1
    # acme's projects gone, globex intact
    assert pa.id not in store.projects and pb.id in store.projects
    # acme's PRE-EXISTING business audit row ("x") is purged; globex's ("y") survives
    actions = {(e["tenant"], e["action"]) for e in store.audit}
    assert ("acme", "x") not in actions and ("globex", "y") in actions
    # the erasure itself is recorded last (a governance tombstone — tagged acme, carries no business data)
    assert any(e["action"] == "tenant.erasure" and e["tenant"] == "acme" for e in store.audit)


def test_tenant_erasure_purges_progress_evidence_completely():
    """Regression (verifier BLOCKER): erasure must remove ALL progress evidence — observations, actual
    events, the transformations linking them, and orphaned activity_pct — not just projects/audit."""
    from scheduling_platform import progress as P
    store, pa, pb = _mt_store()
    pr = store.progress
    # acme progress: an observation + the actual event + transformation + activity_pct it produced
    pr.observations["o-a"] = P.Observation(id="o-a", project_id=pa.id, status_ts=EPOCH, source_system="s",
                                           confidence=1.0, provenance_uri="u", candidate_activity=["A"])
    pr.actual_events.append(P.ActualEvent(id="ae-a", project_id=pa.id, activity_code="A", status_date=EPOCH,
                                          pct_complete=0.5, source="s", observation_id="o-a"))
    pr.transformations.append(P.Transformation(observation_id="o-a", actual_event_id="ae-a", applied_by="u"))
    pr.activity_pct["A"] = 0.5
    # globex progress that must survive
    pr.observations["o-b"] = P.Observation(id="o-b", project_id=pb.id, status_ts=EPOCH, source_system="s",
                                           confidence=1.0, provenance_uri="u", candidate_activity=["Z"])
    pr.actual_events.append(P.ActualEvent(id="ae-b", project_id=pb.id, activity_code="Z", status_date=EPOCH,
                                          pct_complete=0.3, source="s", observation_id="o-b"))
    pr.transformations.append(P.Transformation(observation_id="o-b", actual_event_id="ae-b", applied_by="u"))
    pr.activity_pct["Z"] = 0.3

    client = _app(store=store)
    assert client.post("/tenant/erasure", json={"confirm_tenant": "acme"},
                       headers=_mint("owner", tenant="acme")).status_code == 200
    # acme progress fully gone — including the transformation (no orphaned provenance) and activity_pct["A"]
    assert "o-a" not in pr.observations
    assert all(e.id != "ae-a" for e in pr.actual_events)
    assert all(t.observation_id != "o-a" and t.actual_event_id != "ae-a" for t in pr.transformations)
    assert "A" not in pr.activity_pct
    # globex progress untouched
    assert "o-b" in pr.observations and any(t.observation_id == "o-b" for t in pr.transformations)
    assert pr.activity_pct.get("Z") == 0.3


def test_tenant_erasure_needs_matching_confirmation():
    store, pa, pb = _mt_store()
    client = _app(store=store)
    bad = client.post("/tenant/erasure", json={"confirm_tenant": "globex"},
                      headers=_mint("owner", tenant="acme"))
    assert bad.status_code == 409
    assert pa.id in store.projects                            # nothing purged on mismatch


def test_legacy_null_tenant_cannot_bulk_erase():
    store, pa, pb = _mt_store()
    client = _app(store=store)
    r = client.post("/tenant/erasure", json={"confirm_tenant": ""}, headers=_mint("owner"))  # no tenant claim
    assert r.status_code in (403, 409)
    assert pa.id in store.projects and pb.id in store.projects


# --------------------------------------------------------------------------- cross-tenant isolation sweep
def test_strict_tenant_blocks_cross_tenant_reads_across_routes():
    store, pa, pb = _mt_store()
    client = _app(store=store, strict_tenant=True)
    # acme owner must not read globex's project on any project-scoped GET route
    h = _mint("owner", tenant="acme", sub="acme-owner")
    leaks = []
    for r in client.app.routes:
        methods = getattr(r, "methods", None)
        if not methods or "GET" not in methods or "{project_id}" not in r.path:
            continue
        url = r.path.replace("{project_id}", str(pb.id))
        while "{" in url:
            url = url[:url.index("{")] + "dcma" + url[url.index("}") + 1:]
        resp = client.get(url, headers=h)
        if resp.status_code == 200:
            leaks.append(f"GET {r.path} -> 200 cross-tenant")
    assert not leaks, "cross-tenant read leaked: " + "; ".join(leaks)
