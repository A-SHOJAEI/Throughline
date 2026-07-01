"""B4 baselines / revisions / period history — the governed baseline lifecycle (ADR 0001): multiple
baselines per project, a re-baseline that needs N DISTINCT approvals, approved baselines immutable, and
an as-of history query. Re-baselining is the one sanctioned exception to forecast-only — gated behind
governance, never automatic.

RED until the baseline create/list/approve endpoints + InMemoryStore.approve_baseline exist.
"""
from __future__ import annotations

import datetime as dt
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

from scheduling_platform import api, importer, reforecast
from scheduling_platform import models as M

pytestmark = pytest.mark.contract

EPOCH = dt.date(2026, 6, 1)
SECRET = "test-secret-key-at-least-32-bytes-long"


def _project(tenant="acme"):
    p = M.Project(id=uuid.uuid4(), name="BL", data_date=EPOCH, status="active", tenant_id=tenant)
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=[True] * 5 + [False, False],
                     exceptions=[])
    M.Activity(id=uuid.uuid4(), project=p, source_code="A", name="A", duration_days=5, calendar=cal)
    return p


def _token(sub="alice", tenant="acme", role="owner"):
    return jwt.encode({"sub": sub, "role": role, "tenant": tenant, "projects": []}, SECRET, algorithm="HS256")


def _client(store):
    return TestClient(api.create_app(store=store, jwt_secret=SECRET))


# --------------------------------------------------------------------------- engine governance
def test_engine_rebaseline_requires_threshold_approvals():
    proj = _project()
    with pytest.raises(reforecast.ReBaselineRequiresApproval):
        reforecast.rebaseline(proj, approvals=["alice"], required=2)
    out = reforecast.rebaseline(proj, approvals=["alice", "bob"], required=2)
    assert out["governed"] is True and out["approvals"] == ["alice", "bob"]


def test_engine_rebaseline_counts_distinct_approvers():
    """Defense-in-depth: the engine itself must count DISTINCT approvers, so a duplicate-laden list
    cannot satisfy the threshold even if a direct caller bypasses the store's dedup."""
    proj = _project()
    with pytest.raises(reforecast.ReBaselineRequiresApproval):
        reforecast.rebaseline(proj, approvals=["alice", "alice"], required=2)


def test_api_enforces_a_governed_minimum_of_two_approvals():
    """A client cannot weaken the governance by asking for fewer approvals: re-baselining is a
    MULTI-approval action — a request for required<2 is still held to 2 distinct approvers."""
    store = api.InMemoryStore()
    proj = _project()
    store.add_project(proj)
    client = _client(store)
    bid = client.post(f"/projects/{proj.id}/baselines", json={"snapshot": {}},
                      headers={"Authorization": f"Bearer {_token('alice')}"}).json()["id"]
    # one self-approval with a weakened required=1 (or 0) must NOT finalize
    r = client.post(f"/baselines/{bid}/approvals", json={"required": 1},
                    headers={"Authorization": f"Bearer {_token('alice')}"})
    assert r.json()["status"] == "draft", "the governed minimum (2 distinct) must not be weakenable to 1"
    r0 = client.post(f"/baselines/{bid}/approvals", json={"required": 0},
                     headers={"Authorization": f"Bearer {_token('alice')}"})
    assert r0.json()["status"] == "draft"
    # a second distinct approver finalizes (the floor is 2)
    r2 = client.post(f"/baselines/{bid}/approvals", json={"required": 1},
                     headers={"Authorization": f"Bearer {_token('bob')}"})
    assert r2.json()["status"] == "approved"


# --------------------------------------------------------------------------- API lifecycle
def test_multi_baseline_create_and_list():
    store = api.InMemoryStore()
    proj = _project()
    store.add_project(proj)
    client = _client(store)
    h = {"Authorization": f"Bearer {_token()}"}

    b1 = client.post(f"/projects/{proj.id}/baselines", json={"snapshot": {"rev": 1}}, headers=h)
    b2 = client.post(f"/projects/{proj.id}/baselines", json={"snapshot": {"rev": 2}}, headers=h)
    assert b1.status_code in (200, 201) and b2.status_code in (200, 201)
    assert b1.json()["status"] == "draft"

    hist = client.get(f"/projects/{proj.id}/baselines", headers=h).json()
    assert len({b["id"] for b in hist}) == 2


def test_rebaseline_needs_two_distinct_approvals_then_immutable():
    store = api.InMemoryStore()
    proj = _project()
    store.add_project(proj)
    client = _client(store)
    before = importer.network_version_hash(proj)

    bid = client.post(f"/projects/{proj.id}/baselines", json={"snapshot": {"rev": 1}},
                      headers={"Authorization": f"Bearer {_token('alice')}"}).json()["id"]

    # one approval -> still draft
    r1 = client.post(f"/baselines/{bid}/approvals", json={"required": 2},
                     headers={"Authorization": f"Bearer {_token('alice')}"})
    assert r1.status_code in (200, 202) and r1.json()["status"] == "draft"
    # the SAME approver again must NOT finalize it (distinct approvals required)
    r1b = client.post(f"/baselines/{bid}/approvals", json={"required": 2},
                      headers={"Authorization": f"Bearer {_token('alice')}"})
    assert r1b.json()["status"] == "draft"
    # a second DISTINCT approver finalizes
    r2 = client.post(f"/baselines/{bid}/approvals", json={"required": 2},
                     headers={"Authorization": f"Bearer {_token('bob')}"})
    assert r2.json()["status"] == "approved"

    # immutable once approved: patch -> 409, re-approve -> 409
    assert client.patch(f"/versions/{bid}", json={"snapshot": {"rev": 99}},
                        headers={"Authorization": f"Bearer {_token('alice')}"}).status_code == 409
    assert client.post(f"/baselines/{bid}/approvals", json={"required": 2},
                       headers={"Authorization": f"Bearer {_token('carol')}"}).status_code == 409
    # creating/approving baselines never mutated the project network (ADR 0001)
    assert importer.network_version_hash(proj) == before


def test_as_of_history_returns_the_effective_approved_baseline():
    store = api.InMemoryStore()
    proj = _project()
    store.add_project(proj)
    client = _client(store)

    def make_and_approve(rev, effective):
        bid = client.post(f"/projects/{proj.id}/baselines",
                          json={"snapshot": {"rev": rev}, "effective_date": effective},
                          headers={"Authorization": f"Bearer {_token('alice')}"}).json()["id"]
        for who in ("alice", "bob"):
            client.post(f"/baselines/{bid}/approvals", json={"required": 2},
                        headers={"Authorization": f"Bearer {_token(who)}"})
        return bid

    b_jun = make_and_approve(1, "2026-06-01")
    b_aug = make_and_approve(2, "2026-08-01")

    # as-of July -> the June baseline governs; as-of September -> the August one
    jul = client.get(f"/projects/{proj.id}/baselines?as_of=2026-07-15",
                     headers={"Authorization": f"Bearer {_token()}"}).json()
    sep = client.get(f"/projects/{proj.id}/baselines?as_of=2026-09-15",
                     headers={"Authorization": f"Bearer {_token()}"}).json()
    assert jul["id"] == b_jun and sep["id"] == b_aug
    # before any approved baseline -> 404
    assert client.get(f"/projects/{proj.id}/baselines?as_of=2026-01-01",
                      headers={"Authorization": f"Bearer {_token()}"}).status_code == 404


def test_baseline_lifecycle_tenant_scoped_and_approver_gated():
    store = api.InMemoryStore()
    proj = _project(tenant="acme")
    store.add_project(proj)
    client = _client(store)
    bid = client.post(f"/projects/{proj.id}/baselines", json={"snapshot": {}},
                      headers={"Authorization": f"Bearer {_token('alice', 'acme')}"}).json()["id"]

    # cross-tenant cannot create / list / approve
    hx = {"Authorization": f"Bearer {_token('mallory', 'globex')}"}
    assert client.post(f"/projects/{proj.id}/baselines", json={"snapshot": {}}, headers=hx).status_code == 403
    assert client.get(f"/projects/{proj.id}/baselines", headers=hx).status_code == 403
    assert client.post(f"/baselines/{bid}/approvals", json={"required": 2}, headers=hx).status_code == 403

    # a non-approver (viewer) cannot approve
    assert client.post(f"/baselines/{bid}/approvals", json={"required": 2},
                       headers={"Authorization": f"Bearer {_token('vic', 'acme', 'viewer')}"}).status_code == 403

    # approving a non-existent baseline -> 404
    assert client.post(f"/baselines/{uuid.uuid4()}/approvals", json={"required": 2},
                       headers={"Authorization": f"Bearer {_token('alice', 'acme')}"}).status_code == 404

    # the create + approve are audited
    audit = client.get(f"/audit?entity_id={proj.id}",
                       headers={"Authorization": f"Bearer {_token('alice', 'acme')}"}).json()
    assert "baseline.create" in {e["action"] for e in audit}
