"""A4b — tenant isolation. A principal in tenant A can never reach tenant B's project on ANY
project-scoped endpoint, even as an org-wide owner; listing is tenant-scoped; imports are tenant-bound.
Legacy no-tenant tokens/projects behave as before. RED until enforcement lands.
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
    p = M.Project(id=uuid.uuid4(), name=f"P-{tenant}", data_date=dt.date(2026, 6, 1), status="active",
                  tenant_id=tenant)
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="c", workweek_mask=[True] * 7, exceptions=[])
    M.Activity(id=uuid.uuid4(), project=p, source_code="A", name="A", duration_days=5, calendar=cal)
    return p


def _token(tenant, *, role="owner", projects=()):
    return jwt.encode({"sub": "u", "role": role, "tenant": tenant, "projects": [str(x) for x in projects]},
                      SECRET, algorithm="HS256")


def _app():
    store = api.InMemoryStore()
    a, b = _project("acme"), _project("globex")
    store.add_project(a)
    store.add_project(b)
    app = api.create_app(store=store, jwt_secret=SECRET)
    return TestClient(app), a, b


GET_ENDPOINTS = ["", "/activities", "/cpm", "/relationships", "/health", "/metrics"]


@pytest.mark.parametrize("suffix", GET_ENDPOINTS)
def test_cross_tenant_get_is_forbidden_even_for_owner(suffix):
    client, a, b = _app()
    h = {"Authorization": f"Bearer {_token('acme')}"}            # acme owner (org-wide within acme)
    assert client.get(f"/projects/{a.id}{suffix}", headers=h).status_code != 403   # own tenant: allowed
    assert client.get(f"/projects/{b.id}{suffix}", headers=h).status_code == 403   # other tenant: refused


def test_cross_tenant_forecast_submit_is_forbidden():
    client, a, b = _app()
    h = {"Authorization": f"Bearer {_token('acme')}"}
    assert client.post(f"/projects/{a.id}/forecasts", headers=h, json={}).status_code != 403
    assert client.post(f"/projects/{b.id}/forecasts", headers=h, json={}).status_code == 403


def test_list_projects_is_tenant_scoped():
    client, a, b = _app()
    h = {"Authorization": f"Bearer {_token('acme')}"}
    ids = {p["id"] for p in client.get("/projects", headers=h).json()}
    assert str(a.id) in ids and str(b.id) not in ids           # only acme's project


def test_cross_tenant_job_result_is_not_readable():
    store = api.InMemoryStore()
    a, b = _project("acme"), _project("globex")
    store.add_project(a)
    store.add_project(b)

    def stub(kind, payload):
        return {"ok": True, "project_id": payload.get("project_id")}

    client = TestClient(api.create_app(store=store, executor=stub, jwt_secret=SECRET))
    ha = {"Authorization": f"Bearer {_token('acme')}"}
    hb = {"Authorization": f"Bearer {_token('globex')}"}
    jid = client.post(f"/projects/{a.id}/forecasts", headers=ha, json={}).json()["job_id"]
    assert client.get(f"/jobs/{jid}", headers=ha).status_code == 200        # the owning tenant reads it
    assert client.get(f"/jobs/{jid}", headers=hb).status_code == 404        # another tenant: not found
    assert client.get(f"/jobs/{jid}/result", headers=hb).status_code == 404


def test_cross_tenant_baseline_patch_is_forbidden():
    store = api.InMemoryStore()
    a, b = _project("acme"), _project("globex")
    store.add_project(a)
    store.add_project(b)
    bid = store.add_baseline(b.id, status="draft", snapshot={})
    client = TestClient(api.create_app(store=store, jwt_secret=SECRET))
    h = {"Authorization": f"Bearer {_token('acme')}"}                       # acme owner vs globex's baseline
    assert client.patch(f"/versions/{bid}", headers=h, json={"snapshot": {"x": 1}}).status_code == 403


def test_portfolio_is_tenant_scoped():
    store = api.InMemoryStore()
    store.add_portfolio_snapshot({"project_id": "p-acme", "delay_exposure_wd": 5, "tenant": "acme"})
    store.add_portfolio_snapshot({"project_id": "p-globex", "delay_exposure_wd": 9, "tenant": "globex"})
    client = TestClient(api.create_app(store=store, jwt_secret=SECRET))
    h = {"Authorization": f"Bearer {_token('acme')}"}
    body = client.get("/portfolio", headers=h).json()
    assert {s["project_id"] for s in body["projects"]} == {"p-acme"}        # not globex's row
    assert body["total_delay_exposure_wd"] == 5


def test_legacy_no_tenant_token_is_unaffected():
    # A token without a tenant claim keeps the pre-A4b behavior (owner sees everything).
    client, a, b = _app()
    legacy = jwt.encode({"sub": "u", "role": "owner", "projects": []}, SECRET, algorithm="HS256")
    h = {"Authorization": f"Bearer {legacy}"}
    assert client.get(f"/projects/{a.id}", headers=h).status_code == 200
    assert client.get(f"/projects/{b.id}", headers=h).status_code == 200
