"""A7a — persisted audit log. Every state-changing action emits a provenance row; the trail is
queryable in one hop, tenant-scoped; reads emit nothing. RED until the audit log exists.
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


def _project(tenant="acme"):
    p = M.Project(id=uuid.uuid4(), name="P", data_date=dt.date(2026, 6, 1), status="active", tenant_id=tenant)
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="c", workweek_mask=[True] * 7, exceptions=[])
    M.Activity(id=uuid.uuid4(), project=p, source_code="A", name="A", duration_days=5, calendar=cal)
    return p


def _token(tenant="acme", role="owner", projects=()):
    return jwt.encode({"sub": "alice", "role": role, "tenant": tenant, "projects": [str(x) for x in projects]},
                      SECRET, algorithm="HS256")


def _app(tenant="acme"):
    store = api.InMemoryStore()
    p = _project(tenant)
    store.add_project(p)
    client = TestClient(api.create_app(store=store, executor=lambda k, pl: {"ok": True}, jwt_secret=SECRET))
    return client, store, p


def test_state_change_emits_audit_row_queryable_by_entity():
    client, _store, p = _app()
    h = {"Authorization": f"Bearer {_token()}"}
    client.post(f"/projects/{p.id}/forecasts", headers=h, json={})
    events = client.get(f"/audit?entity_id={p.id}", headers=h).json()
    assert any(e["action"] == "forecast.submit" and e["actor"] == "alice"
               and e["entity_id"] == str(p.id) for e in events)


def test_read_emits_no_audit_row():
    client, _store, p = _app()
    h = {"Authorization": f"Bearer {_token()}"}
    client.get(f"/projects/{p.id}/cpm", headers=h)
    assert client.get(f"/audit?entity_id={p.id}", headers=h).json() == []   # GET is not a state change


def test_audit_is_tenant_scoped():
    client, _store, p = _app("acme")
    client.post(f"/projects/{p.id}/forecasts", headers={"Authorization": f"Bearer {_token('acme')}"}, json={})
    other = client.get(f"/audit?entity_id={p.id}", headers={"Authorization": f"Bearer {_token('globex')}"}).json()
    assert other == []                                                      # globex sees none of acme's events


def test_baseline_patch_emits_audit():
    store = api.InMemoryStore()
    p = _project("acme")
    store.add_project(p)
    bid = store.add_baseline(p.id, status="draft", snapshot={})
    client = TestClient(api.create_app(store=store, jwt_secret=SECRET))
    h = {"Authorization": f"Bearer {_token('acme')}"}
    client.patch(f"/versions/{bid}", headers=h, json={"snapshot": {"x": 1}})
    events = client.get(f"/audit?entity_id={bid}", headers=h).json()
    assert any(e["action"] == "baseline.patch" for e in events)
