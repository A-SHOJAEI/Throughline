"""A1 — SQLAlchemy-backed store: the authoring + baseline domain survives a PROCESS RESTART, the
served authoring-read/CPM path runs on Postgres, migrations-on-boot are drift-free, and baseline
immutability holds in the database. RED until scheduling_platform.persistence exists.

Real Postgres via the shared testcontainer (`sql_url`); each test owns its schema lifecycle.
"""
from __future__ import annotations

import datetime as dt
import pathlib
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

from scheduling_platform import api, cpm, persistence
from scheduling_platform import models as M
from scheduling_platform.db import Base
from scheduling_platform.errors import BaselineImmutableError

pytestmark = pytest.mark.contract

SECRET = "test-secret-key-at-least-32-bytes-long"


def _build_project():
    """A 2-activity FS chain with explicit ids (so CPM can key on them before persistence)."""
    p = M.Project(id=uuid.uuid4(), name="Persisted", data_date=dt.date(2026, 6, 1), status="active")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=[True] * 7, exceptions=[])
    a = M.Activity(id=uuid.uuid4(), project=p, source_code="A", name="Excavate", duration_days=5, calendar=cal)
    b = M.Activity(id=uuid.uuid4(), project=p, source_code="B", name="Pour", duration_days=3, calendar=cal)
    M.Relationship(id=uuid.uuid4(), project=p, predecessor=a, successor=b,
                   type=M.RelationshipType.FS, lag_days=0, calendar=cal)
    return p


def _fresh_schema(url):
    eng = persistence.make_engine(url)
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    return eng


def test_restart_round_trip_preserves_cpm_and_baseline(sql_url):
    p = _build_project()
    expected = cpm.compute(p)

    eng1 = _fresh_schema(sql_url)
    try:
        store1 = persistence.SqlAlchemyStore(eng1)
        pid = store1.add_project(p)
        bid = store1.add_baseline(pid, status="approved",
                                  snapshot={"activities": [{"code": "A", "dur": 5}]},
                                  approvals=["alice", "bob"])
    finally:
        eng1.dispose()                               # the process "restarts" — no shared session/cache

    eng2 = persistence.make_engine(sql_url)
    try:
        store2 = persistence.SqlAlchemyStore(eng2)
        p2 = store2.projects.get(pid)
        got = cpm.compute(p2)
        assert got.project_finish == expected.project_finish
        assert {str(x) for x in got.critical} == {str(x) for x in expected.critical}
        assert {str(k): v for k, v in got.total_float.items()} == {str(k): v for k, v in expected.total_float.items()}

        b2 = store2.baselines.get(bid)
        assert b2["status"] == "approved"
        assert b2["snapshot"] == {"activities": [{"code": "A", "dur": 5}]}
        assert b2["approvals"] == ["alice", "bob"]
    finally:
        Base.metadata.drop_all(eng2)
        eng2.dispose()


def test_restore_rejects_unsupported_backup_format():
    from scheduling_platform import backup
    with pytest.raises(ValueError):
        backup.restore_snapshot(engine=None, snapshot={"format": 999, "tables": {}})   # guard before any DB op


def test_order_rows_puts_self_referential_parents_before_children():
    # Deterministic guard for the self-FK restore bug: a child given BEFORE its parent must be reordered
    # parents-first so a non-deferred self-FK (wbs_node.parent_id) isn't violated on insert.
    from scheduling_platform import backup

    ordered = backup._order_rows(M.WBSNode.__table__,
                                 [{"id": "l", "parent_id": "m"}, {"id": "m", "parent_id": "r"},
                                  {"id": "r", "parent_id": None}])   # worst case: child-first
    pos = {row["id"]: i for i, row in enumerate(ordered)}
    assert pos["r"] < pos["m"] < pos["l"]                            # every parent before its child


def test_backup_module_registers_models_when_imported_standalone():
    # B1 guard: importing ONLY scheduling_platform.backup must populate Base.metadata (else dump()=empty).
    import subprocess
    import sys

    code = ("import scheduling_platform.backup\n"
            "from scheduling_platform.db import Base\n"
            "print(len(Base.metadata.sorted_tables))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         cwd=str(pathlib.Path(__file__).resolve().parents[2]))
    assert out.returncode == 0, out.stderr
    assert int(out.stdout.strip()) > 0                               # tables registered, not empty


def test_backup_wipe_restore_reproduces_data_exactly(sql_url, tmp_path):
    from scheduling_platform import backup

    p = _build_project()
    # a self-referential WBS hierarchy (root → child) — the exact case that broke the naive restore
    root = M.WBSNode(id=uuid.uuid4(), project=p, code="1", name="root")
    child = M.WBSNode(id=uuid.uuid4(), project=p, code="1.1", name="child", parent=root)
    expected = cpm.compute(p)
    eng = _fresh_schema(sql_url)
    try:
        store = persistence.SqlAlchemyStore(eng)
        pid = store.add_project(p)
        bid = store.add_baseline(pid, status="approved", snapshot={"a": 1}, approvals=["alice"])
        store.record_audit(actor="alice", tenant="acme", action="forecast.submit",
                           entity_type="project", entity_id=str(pid), detail={"job_id": "j1"})

        artifact = tmp_path / "backup.pkl"
        backup.backup(eng, str(artifact))
        assert artifact.exists() and artifact.stat().st_size > 0      # durable artifact on disk

        Base.metadata.drop_all(eng)                                  # wipe
        Base.metadata.create_all(eng)
        assert persistence.SqlAlchemyStore(eng).get_project(pid) is None   # really gone

        backup.restore(eng, str(artifact))                           # restore from the artifact
        store2 = persistence.SqlAlchemyStore(eng)
        got = cpm.compute(store2.get_project(pid))
        assert got.project_finish == expected.project_finish         # project graph reproduced
        assert {str(x) for x in got.critical} == {str(x) for x in expected.critical}
        b2 = store2.get_baseline(bid)
        assert b2["status"] == "approved" and b2["snapshot"] == {"a": 1} and b2["approvals"] == ["alice"]
        assert any(e["action"] == "forecast.submit" for e in store2.audit_query(entity_id=str(pid)))
        # the self-referential WBS hierarchy restored, parent link intact
        p2 = store2.get_project(pid)
        wbs = {n.code: n for n in p2.wbs_nodes}
        assert set(wbs) == {"1", "1.1"} and wbs["1.1"].parent_id == wbs["1"].id
    finally:
        Base.metadata.drop_all(eng)
        eng.dispose()


def test_audit_event_persists_across_restart(sql_url):
    eng = _fresh_schema(sql_url)
    try:
        store = persistence.SqlAlchemyStore(eng)
        store.record_audit(actor="alice", tenant="acme", action="forecast.submit",
                           entity_type="project", entity_id="pid-1", detail={"job_id": "j1"})
    finally:
        eng.dispose()                                  # restart
    eng2 = persistence.make_engine(sql_url)
    try:
        events = persistence.SqlAlchemyStore(eng2).audit_query(entity_id="pid-1")
        assert len(events) == 1
        assert events[0]["action"] == "forecast.submit" and events[0]["actor"] == "alice"
        assert events[0]["tenant"] == "acme" and events[0]["detail"] == {"job_id": "j1"}
    finally:
        Base.metadata.drop_all(eng2)
        eng2.dispose()


def test_migrations_on_boot_are_drift_free(sql_url):
    try:
        persistence.downgrade_base(sql_url)          # defensively clear any stale alembic_version
    except Exception:
        pass
    eng = persistence.make_engine(sql_url)
    Base.metadata.drop_all(eng)
    eng.dispose()
    persistence.run_migrations(sql_url)              # alembic upgrade head on a fresh database
    eng = persistence.make_engine(sql_url)
    try:
        assert persistence.schema_drift(eng) == []   # models match the migrated schema, no drift
    finally:
        eng.dispose()
        persistence.downgrade_base(sql_url)          # clear tables + alembic_version (pristine for the next test)


def test_store_surface_and_shims(sql_url):
    eng = _fresh_schema(sql_url)
    try:
        p = _build_project()
        store = persistence.SqlAlchemyStore(eng)
        pid = store.add_project(p)
        assert [str(x.id) for x in store.list_projects()] == [str(pid)]
        assert store.get_project(uuid.uuid4()) is None        # unknown project
        assert store.get_baseline(uuid.uuid4()) is None        # unknown baseline
        with pytest.raises(KeyError):
            store.mutate_baseline(uuid.uuid4(), status="x")    # unknown baseline

        # sequenced-store shims behave like the in-memory store (documented; A2/A7/follow-up)
        store.add_portfolio_snapshot({"project_id": str(pid), "delay_exposure_wd": 3})
        assert store.portfolio_snapshots[0]["delay_exposure_wd"] == 3
        cb = store.add_compare_baseline(pid, p)
        assert cb in store.compare_baselines
        store.set_locations(pid, ["L1", "L2"])
        assert store.project_locations[pid] == ["L1", "L2"]
        nid = store.add_narrative(pid, {"status": "awaiting_approval"})
        assert nid in store.narratives
    finally:
        Base.metadata.drop_all(eng)
        eng.dispose()


def test_api_authoring_reads_served_from_postgres(sql_url):
    p = _build_project()
    expected = cpm.compute(p)
    eng = _fresh_schema(sql_url)
    try:
        store = persistence.SqlAlchemyStore(eng)
        pid = store.add_project(p)
        app = api.create_app(store=store, jwt_secret=SECRET)
        client = TestClient(app)
        token = jwt.encode({"sub": "u1", "role": "controls", "projects": [str(pid)]}, SECRET, algorithm="HS256")
        h = {"Authorization": f"Bearer {token}"}

        assert {x["id"] for x in client.get("/projects", headers=h).json()} == {str(pid)}
        acts = client.get(f"/projects/{pid}/activities", headers=h).json()
        assert {a["source_code"] for a in acts} == {"A", "B"}
        cpm_body = client.get(f"/projects/{pid}/cpm", headers=h).json()
        assert cpm_body["project_finish"] == expected.project_finish.isoformat()
        assert client.get(f"/projects/{pid}/health", headers=h).status_code == 200
    finally:
        Base.metadata.drop_all(eng)
        eng.dispose()


def test_draft_baseline_can_be_mutated(sql_url):
    # The listener is selective — a DRAFT baseline is freely mutable (only APPROVED is frozen).
    eng = _fresh_schema(sql_url)
    try:
        store = persistence.SqlAlchemyStore(eng)
        pid = store.add_project(_build_project())
        bid = store.add_baseline(pid, status="draft", snapshot={"x": 1})
        store.mutate_baseline(bid, snapshot={"x": 2})         # allowed (still draft)
        assert store.get_baseline(bid)["snapshot"] == {"x": 2}
    finally:
        Base.metadata.drop_all(eng)
        eng.dispose()


def test_baseline_immutability_holds_across_a_restart(sql_url):
    # Governed draft→approved transition, then a PROCESS RESTART, then a rejected mutation — proving
    # immutability is enforced from the DB state (ADR 0001), not just within one process.
    eng1 = _fresh_schema(sql_url)
    try:
        store1 = persistence.SqlAlchemyStore(eng1)
        pid = store1.add_project(_build_project())
        bid = store1.add_baseline(pid, status="draft", snapshot={"x": 1})
        store1.approve_baseline(bid, approver="alice")        # draft→approved (the allowed transition)
        assert store1.get_baseline(bid)["status"] == "approved"
    finally:
        eng1.dispose()                                        # restart

    eng2 = persistence.make_engine(sql_url)
    try:
        store2 = persistence.SqlAlchemyStore(eng2)
        assert store2.get_baseline(bid)["approvals"] == ["alice"]   # approval survived the restart
        with pytest.raises(BaselineImmutableError):
            store2.mutate_baseline(bid, status="superseded")  # rejected from the persisted approved state
    finally:
        Base.metadata.drop_all(eng2)
        eng2.dispose()


def test_backfill_tenant_stamps_only_null_projects(sql_url):
    """Hardening (A4b S2): backfill_tenant stamps tenant_id on legacy NULL-tenant projects (and only
    those), is idempotent, and leaves already-tagged projects untouched — the step before flipping
    TL_STRICT_TENANT on for a real multi-tenant deployment."""
    eng = _fresh_schema(sql_url)
    try:
        store = persistence.SqlAlchemyStore(eng)
        cal_ok = M.Calendar(id=uuid.uuid4(), name="c", workweek_mask=[True] * 7, exceptions=[])
        # two legacy (no tenant) projects + one already tagged
        p_null1 = M.Project(id=uuid.uuid4(), name="legacy-1", data_date=dt.date(2026, 6, 1), status="active")
        p_null2 = M.Project(id=uuid.uuid4(), name="legacy-2", data_date=dt.date(2026, 6, 1), status="active")
        p_tagged = M.Project(id=uuid.uuid4(), name="tagged", data_date=dt.date(2026, 6, 1),
                             status="active", tenant_id="globex")
        for p in (p_null1, p_null2, p_tagged):
            store.add_project(p)

        n = persistence.backfill_tenant(eng, tenant="acme")
        assert n == 2                                            # only the two NULL-tenant rows
        assert store.get_project(p_null1.id).tenant_id == "acme"
        assert store.get_project(p_null2.id).tenant_id == "acme"
        assert store.get_project(p_tagged.id).tenant_id == "globex"   # already-tagged untouched
        assert persistence.backfill_tenant(eng, tenant="acme") == 0   # idempotent
    finally:
        Base.metadata.drop_all(eng)
