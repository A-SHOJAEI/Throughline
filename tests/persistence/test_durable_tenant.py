"""Track B.3 — D3 tenant export/erasure on the PRODUCTION store. SqlAlchemyStore.export_tenant /
purge_tenant work on Postgres (so the /tenant/* endpoints don't AttributeError on the SQL store), are
per-tenant scoped, cascade-delete the tenant's projects + baselines + forecasts + progress + audit, leave
other tenants intact, and the erasure survives a restart. Real Postgres via the testcontainer (`sql_url`)."""
from __future__ import annotations

import datetime as dt
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

from scheduling_platform import api, persistence
from scheduling_platform import models as M
from scheduling_platform import progress as P
from scheduling_platform.db import Base

pytestmark = pytest.mark.contract
EPOCH = dt.date(2026, 6, 1)
SECRET = "test-secret-key-at-least-32-bytes-long"


def _project(tenant):
    p = M.Project(id=uuid.uuid4(), name=f"{tenant}-proj", data_date=EPOCH, status="active", tenant_id=tenant)
    M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=[True] * 7, exceptions=[])
    return p


def _fresh_schema(url):
    eng = persistence.make_engine(url)
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    return eng


def _seed(store, tenant):
    pid = store.add_project(_project(tenant))
    store.add_baseline(pid, status="approved", snapshot={"activities": []})
    store.add_forecast(pid, {"p50_days": 8, "status": "forecast"})
    store.record_audit(actor="u", tenant=tenant, action="x", entity_type="project", entity_id=str(pid))
    store.progress.observations[f"o-{tenant}"] = P.Observation(
        id=f"o-{tenant}", project_id=pid, status_ts=EPOCH, source_system="m", confidence=0.9,
        provenance_uri="u", candidate_activity=["A"], review_state="accepted")
    store.persist_progress(pid)
    return pid


def test_export_tenant_is_scoped_on_sql(sql_url):
    eng = _fresh_schema(sql_url)
    try:
        store = persistence.SqlAlchemyStore(eng)
        a = _seed(store, "acme")
        _seed(store, "globex")
        bundle = store.export_tenant("acme")
        assert {p["id"] for p in bundle["projects"]} == {str(a)}
        assert len(bundle["baselines"]) == 1 and len(bundle["forecasts"]) == 1
        assert all(e["tenant"] == "acme" for e in bundle["audit"])
    finally:
        Base.metadata.drop_all(eng)
        eng.dispose()


def test_purge_tenant_on_sql_survives_restart(sql_url):
    eng1 = _fresh_schema(sql_url)
    try:
        store = persistence.SqlAlchemyStore(eng1)
        a = _seed(store, "acme")
        b = _seed(store, "globex")
        counts = store.purge_tenant("acme")
        assert counts["projects"] == 1 and counts["forecasts"] == 1 and counts["baselines"] == 1
    finally:
        eng1.dispose()                               # restart

    eng2 = persistence.make_engine(sql_url)
    try:
        store2 = persistence.SqlAlchemyStore(eng2)   # hydrates progress; queries DB
        # acme fully gone, globex intact — across projects, forecasts, audit, and progress
        assert store2.projects.get(a) is None and store2.projects.get(b) is not None
        assert all(str(f["project_id"]) != str(a) for f in store2.list_forecasts().values())
        assert any(str(f["project_id"]) == str(b) for f in store2.list_forecasts().values())
        assert store2.audit_query(tenant="acme") == [] and len(store2.audit_query(tenant="globex")) == 1
        assert "o-acme" not in store2.progress.observations and "o-globex" in store2.progress.observations
    finally:
        Base.metadata.drop_all(eng2)
        eng2.dispose()


def test_tenant_endpoints_work_on_sql_store(sql_url):
    """The /tenant/* endpoints (D3) no longer AttributeError on the production store."""
    eng = _fresh_schema(sql_url)
    try:
        store = persistence.SqlAlchemyStore(eng)
        _seed(store, "acme")
        client = TestClient(api.create_app(store=store, jwt_secret=SECRET))
        h = {"Authorization": "Bearer " + jwt.encode(
            {"sub": "o", "role": "owner", "projects": [], "tenant": "acme"}, SECRET, algorithm="HS256")}
        assert client.get("/tenant/export", headers=h).status_code == 200
        r = client.post("/tenant/erasure", json={"confirm_tenant": "acme"}, headers=h)
        assert r.status_code == 200 and r.json()["projects"] == 1
    finally:
        Base.metadata.drop_all(eng)
        eng.dispose()
