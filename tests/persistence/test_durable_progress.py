"""Track B.1 — the progress aggregate (observations/actuals/transformations/status-periods/activity_pct)
survives a PROCESS RESTART on real Postgres, round-trips exactly, is per-project scoped, and is erased by
purge_project. Real Postgres via the shared testcontainer (`sql_url`); each test owns its schema lifecycle."""
from __future__ import annotations

import datetime as dt
import uuid

import pytest

from scheduling_platform import persistence, progress_repo
from scheduling_platform import progress as P
from scheduling_platform.db import Base

pytestmark = pytest.mark.contract
EPOCH = dt.date(2026, 6, 1)


def _populate(store_progress, pid, *, code="A", obs="o1", ae="ae1", per="p1"):
    store_progress.observations[obs] = P.Observation(
        id=obs, project_id=pid, status_ts=EPOCH, source_system="manual", confidence=0.9,
        provenance_uri="rfi://1", candidate_activity=[code], est_pct=0.5, review_state="accepted")
    store_progress.actual_events.append(P.ActualEvent(
        id=ae, project_id=pid, activity_code=code, status_date=EPOCH, pct_complete=0.5,
        source="manual", observation_id=obs))
    store_progress.transformations.append(P.Transformation(obs, ae, "alice"))
    store_progress.activity_pct[code] = 0.5
    store_progress.periods.append(P.StatusPeriod(
        id=per, project_id=pid, status_date=EPOCH, state="open", sequence=1, opened_by="alice"))


def _fresh_schema(url):
    eng = persistence.make_engine(url)
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    return eng


# --------------------------------------------------------------------------- round-trip (no DB)
def test_dump_load_round_trips_the_aggregate_exactly():
    pid = uuid.uuid4()
    src = P.ProgressStore()
    _populate(src, pid)
    payload = progress_repo.dump_project(src, pid)
    dst = P.ProgressStore()
    progress_repo.load_into(dst, pid, payload)
    o = dst.observations["o1"]
    assert o.project_id == pid and o.status_ts == EPOCH and o.review_state == "accepted"
    assert o.candidate_activity == ["A"] and o.confidence == 0.9
    assert [(a.id, a.project_id, a.activity_code, a.status_date) for a in dst.actual_events] == \
           [("ae1", pid, "A", EPOCH)]
    assert [(t.observation_id, t.actual_event_id) for t in dst.transformations] == [("o1", "ae1")]
    assert dst.activity_pct == {"A": 0.5}
    p = dst.periods[0]
    assert p.id == "p1" and p.project_id == pid and p.state == "open" and p.status_date == EPOCH


# --------------------------------------------------------------------------- restart survival (DB)
def test_progress_survives_process_restart(sql_url):
    pid = uuid.uuid4()
    eng1 = _fresh_schema(sql_url)
    try:
        store1 = persistence.SqlAlchemyStore(eng1)
        _populate(store1.progress, pid)
        store1.persist_progress(pid)
    finally:
        eng1.dispose()                               # the process "restarts" — no shared session/cache

    eng2 = persistence.make_engine(sql_url)
    try:
        store2 = persistence.SqlAlchemyStore(eng2)   # __init__ hydrates from progress_state
        assert "o1" in store2.progress.observations
        assert store2.progress.observations["o1"].project_id == pid
        assert any(a.id == "ae1" and a.project_id == pid for a in store2.progress.actual_events)
        assert any(t.observation_id == "o1" for t in store2.progress.transformations)
        assert store2.progress.activity_pct.get("A") == 0.5
        assert any(p.id == "p1" and p.state == "open" for p in store2.progress.periods)
    finally:
        Base.metadata.drop_all(eng2)
        eng2.dispose()


# --------------------------------------------------------------------------- per-project scoping (DB)
def test_snapshot_is_per_project_and_purge_erases_it(sql_url):
    a, b = uuid.uuid4(), uuid.uuid4()
    eng = _fresh_schema(sql_url)
    try:
        store = persistence.SqlAlchemyStore(eng)
        _populate(store.progress, a, code="A", obs="oa", ae="aea", per="pa")
        _populate(store.progress, b, code="Z", obs="ob", ae="aeb", per="pb")
        store.persist_progress()                     # all projects

        # project A's row carries only A's rows
        from sqlalchemy import select
        from scheduling_platform.models.observation import ProgressState
        with store._Session() as s:
            row_a = s.get(ProgressState, a)
            assert {o["id"] for o in row_a.payload["observations"]} == {"oa"}
            assert "Z" not in row_a.payload["activity_pct"]
            assert len(list(s.execute(select(ProgressState)).scalars().all())) == 2

        store.purge_project(a)                        # erasure (D3)
    finally:
        # a fresh store must NOT resurrect A; B survives
        store3 = persistence.SqlAlchemyStore(persistence.make_engine(sql_url))
        try:
            assert "oa" not in store3.progress.observations and "ob" in store3.progress.observations
            assert all(p.project_id != a for p in store3.progress.periods)
        finally:
            Base.metadata.drop_all(eng)
            eng.dispose()


# --------------------------------------------------------------------------- in-memory no-op
def test_inmemory_persist_progress_is_a_noop():
    from scheduling_platform.api import InMemoryStore
    store = InMemoryStore()
    pid = uuid.uuid4()
    _populate(store.progress, pid)
    store.persist_progress(pid)                       # must not raise and must not lose data
    assert "o1" in store.progress.observations
