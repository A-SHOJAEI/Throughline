"""Track B.2 — a promoted forecast survives a PROCESS RESTART on real Postgres, and SqlAlchemyStore.forecasts
exposes the same record shape as InMemoryStore.forecasts (so export/purge + readers are store-agnostic).
Real Postgres via the shared testcontainer (`sql_url`)."""
from __future__ import annotations

import datetime as dt
import uuid

import pytest

from scheduling_platform import persistence
from scheduling_platform import models as M
from scheduling_platform.db import Base

pytestmark = pytest.mark.contract
EPOCH = dt.date(2026, 6, 1)

_ARTIFACT = {"p50_days": 8, "p80_days": 11,
             "percentiles": {"p50": "2026-08-09", "p80": "2026-08-14"},
             "drivers": [{"id": "A", "name": "Excavate", "score": 0.61}],
             "status": "forecast", "artifact": "forecast"}


def _project():
    p = M.Project(id=uuid.uuid4(), name="Fcast", data_date=EPOCH, status="active", tenant_id="acme")
    M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=[True] * 7, exceptions=[])
    return p


def _fresh_schema(url):
    eng = persistence.make_engine(url)
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    return eng


def test_forecast_survives_process_restart(sql_url):
    eng1 = _fresh_schema(sql_url)
    try:
        store1 = persistence.SqlAlchemyStore(eng1)
        pid = store1.add_project(_project())
        fid = store1.add_forecast(pid, dict(_ARTIFACT))
    finally:
        eng1.dispose()                                   # process "restart"

    eng2 = persistence.make_engine(sql_url)
    try:
        store2 = persistence.SqlAlchemyStore(eng2)
        f = store2.forecasts.get(fid)
        assert f is not None and f["id"] == fid and str(f["project_id"]) == str(pid)
        assert f["p50_days"] == 8 and f["percentiles"]["p50"] == "2026-08-09"
        assert f["drivers"][0]["score"] == 0.61
    finally:
        Base.metadata.drop_all(eng2)
        eng2.dispose()


def test_forecasts_view_shape_matches_inmemory(sql_url):
    # InMemoryStore reference shape
    from scheduling_platform.api import InMemoryStore
    mem = InMemoryStore()
    mpid = uuid.uuid4()
    mfid = mem.add_forecast(mpid, dict(_ARTIFACT))
    mrec = mem.forecasts[mfid]

    eng = _fresh_schema(sql_url)
    try:
        store = persistence.SqlAlchemyStore(eng)
        pid = store.add_project(_project())
        fid = store.add_forecast(pid, dict(_ARTIFACT))
        items = dict(store.forecasts.items())
        assert fid in items
        srec = items[fid]
        # same keys + same artifact fields as the in-memory record (id + project_id + payload)
        assert set(srec) == set(mrec)
        assert srec["status"] == mrec["status"] and srec["drivers"] == mrec["drivers"]
        assert "id" in srec and "project_id" in srec
    finally:
        Base.metadata.drop_all(eng)
        eng.dispose()


def test_get_forecast_tolerates_malformed_key_and_date_payload(sql_url):
    """Hardening (verifier): a malformed/empty key → None (parity with InMemoryStore dict.get); a Python
    date anywhere in the artifact must not crash the JSONB insert (coerced to a string)."""
    eng = _fresh_schema(sql_url)
    try:
        store = persistence.SqlAlchemyStore(eng)
        assert store.forecasts.get("not-a-uuid") is None and store.forecasts.get("") is None
        pid = store.add_project(_project())
        fid = store.add_forecast(pid, {"as_of": EPOCH, "p50_days": 8})   # a date object in the payload
        rec = store.get_forecast(fid)
        assert rec is not None and rec["as_of"] == EPOCH.isoformat() and rec["p50_days"] == 8
    finally:
        Base.metadata.drop_all(eng)
        eng.dispose()


def test_promoted_scenario_forecast_persists(sql_url):
    from scheduling_platform import scenarios
    # a minimal scenario result with one option that promote_to_forecast can turn into a forecast
    result = {"artifact": "scenario",
              "options": [{"makespan": 9, "p50_days": 9, "percentiles": {"p50": "2026-08-10"}, "drivers": []}]}
    eng = _fresh_schema(sql_url)
    try:
        store = persistence.SqlAlchemyStore(eng)
        pid = store.add_project(_project())
        forecast = scenarios.promote_to_forecast(result, 0, project_id=pid)
        fid = store.add_forecast(pid, forecast)          # the promote_scenario path — no AttributeError
        assert store.get_forecast(fid) is not None
    finally:
        Base.metadata.drop_all(eng)
        eng.dispose()
