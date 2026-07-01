"""Hardening — tenant fail-closed (strict) mode (A4b S2). Default stays fail-open (single-tenant
back-compat); with strict on, a principal that carries a tenant is denied any untagged or cross-tenant
resource. Plus a backfill helper that stamps legacy NULL tenants before the flip.

RED until create_app(strict_tenant=...) + _same_tenant(strict=) + persistence.backfill_tenant exist.
"""
from __future__ import annotations

import datetime as dt
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

from scheduling_platform import api
from scheduling_platform import models as M

pytestmark = pytest.mark.contract

SECRET = "test-secret-key-at-least-32-bytes-long"


def _project(tenant):
    return M.Project(id=uuid.uuid4(), name="P", data_date=dt.date(2026, 6, 1), status="active",
                     tenant_id=tenant)


def _token(tenant):
    claims = {"sub": "u", "role": "owner", "projects": []}
    if tenant is not None:
        claims["tenant"] = tenant
    return jwt.encode(claims, SECRET, algorithm="HS256")


def _client(strict):
    store = api.InMemoryStore()
    acme = _project("acme")
    none_t = _project(None)
    globex = _project("globex")
    for p in (acme, none_t, globex):
        store.add_project(p)
    app = api.create_app(store=store, jwt_secret=SECRET, strict_tenant=strict)
    return TestClient(app), acme, none_t, globex


# --------------------------------------------------------------------------- strict mode
def test_strict_denies_untagged_and_cross_tenant_allows_same():
    client, acme, none_t, globex = _client(strict=True)
    h = {"Authorization": f"Bearer {_token('acme')}"}
    assert client.get(f"/projects/{acme.id}", headers=h).status_code == 200       # same tenant: allowed
    assert client.get(f"/projects/{globex.id}", headers=h).status_code == 403     # cross tenant: denied
    assert client.get(f"/projects/{none_t.id}", headers=h).status_code == 403     # untagged: denied (strict)
    # the /projects list is filtered to only the principal's tenant
    listed = {p["id"] for p in client.get("/projects", headers=h).json()}
    assert str(acme.id) in listed and str(globex.id) not in listed and str(none_t.id) not in listed


def test_strict_still_allows_legacy_no_tenant_principal():
    client, acme, none_t, globex = _client(strict=True)
    h = {"Authorization": f"Bearer {_token(None)}"}                                # legacy single-tenant token
    for p in (acme, none_t, globex):
        assert client.get(f"/projects/{p.id}", headers=h).status_code == 200       # unconstrained


# --------------------------------------------------------------------------- default (fail-open) unchanged
def test_default_fail_open_unchanged():
    client, acme, none_t, globex = _client(strict=False)
    h = {"Authorization": f"Bearer {_token('acme')}"}
    assert client.get(f"/projects/{acme.id}", headers=h).status_code == 200
    assert client.get(f"/projects/{none_t.id}", headers=h).status_code == 200      # untagged still allowed
    assert client.get(f"/projects/{globex.id}", headers=h).status_code == 403      # cross-tenant still denied


# --------------------------------------------------------------------------- _same_tenant unit matrix
def test_strict_portfolio_excludes_untagged_and_cross_tenant():
    store = api.InMemoryStore()
    for t, code in (("acme", "p-acme"), (None, "p-none"), ("globex", "p-gx")):
        store.add_portfolio_snapshot({"project_id": code, "delay_exposure_wd": 10, "tenant": t,
                                      "milestone_confidence": 0.8, "productivity_drift": 0.0})
    h = {"Authorization": f"Bearer {_token('acme')}"}

    strict = TestClient(api.create_app(store=store, jwt_secret=SECRET, strict_tenant=True))
    body = strict.get("/portfolio", headers=h).json()
    assert body["project_count"] == 1 and {s["project_id"] for s in body["projects"]} == {"p-acme"}

    lax = TestClient(api.create_app(store=store, jwt_secret=SECRET, strict_tenant=False))
    assert lax.get("/portfolio", headers=h).json()["project_count"] == 2     # acme + legacy untagged


def test_job_tenant_ok_strict_denies_untagged_and_cross():
    class _Q:
        def __init__(self, jt):
            self._jt = jt
        def job_tenant(self, job_id):
            return self._jt
    acme = api.Principal(sub="u", role="owner", tenant="acme")
    legacy = api.Principal(sub="u", role="owner", tenant=None)
    # strict: a tenant'd principal is denied an untagged or cross-tenant job; same-tenant allowed
    assert api._job_tenant_ok(acme, _Q("acme"), "j", strict=True) is True
    assert api._job_tenant_ok(acme, _Q(None), "j", strict=True) is False
    assert api._job_tenant_ok(acme, _Q("globex"), "j", strict=True) is False
    # legacy principal unconstrained; non-strict keeps untagged readable
    assert api._job_tenant_ok(legacy, _Q(None), "j", strict=True) is True
    assert api._job_tenant_ok(acme, _Q(None), "j", strict=False) is True


@pytest.mark.parametrize("ptenant,rtenant,strict,allowed", [
    ("acme", "acme", True, True), ("acme", "globex", True, False), ("acme", None, True, False),
    (None, "acme", True, True),  (None, None, True, True),
    ("acme", None, False, True), ("acme", "globex", False, False), ("acme", "acme", False, True),
])
def test_same_tenant_matrix(ptenant, rtenant, strict, allowed):
    principal = api.Principal(sub="u", role="owner", tenant=ptenant)
    proj = _project(rtenant)
    assert api._same_tenant(principal, proj, strict=strict) is allowed
