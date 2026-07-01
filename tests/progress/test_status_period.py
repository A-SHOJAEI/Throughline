"""B1 status-update cycle — the weekly/monthly update loop: open a status period at a status date,
enter actuals in bulk (high-confidence flows through ingest → re-forecast; low-confidence queues for
review), then CLOSE the period — after which it is immutable and audited (ADR 0001/0005/0006).

RED until progress.{StatusPeriod,open_period,enter_actuals,close_period,period_history,
reforecast_actuals} + the status-period API endpoints exist.
"""
from __future__ import annotations

import datetime as dt
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

from scheduling_platform import api, bayes, progress, reforecast
from scheduling_platform import models as M
from scheduling_platform.models.enums import RelationshipType as RT

pytestmark = pytest.mark.contract

EPOCH = dt.date(2026, 6, 1)
SECRET = "test-secret-key-at-least-32-bytes-long"


def _chain(n=3, dur=10, tenant="acme"):
    p = M.Project(id=uuid.uuid4(), name="Update", data_date=EPOCH, status="active", tenant_id=tenant)
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=[True] * 7, exceptions=[])
    codes = [chr(ord("A") + i) for i in range(n)]
    prev = None
    for c in codes:
        a = M.Activity(id=uuid.uuid4(), project=p, source_code=c, name=c, duration_days=dur, calendar=cal)
        if prev is not None:
            M.Relationship(id=uuid.uuid4(), project=p, predecessor=prev, successor=a, type=RT.FS,
                           lag_days=0, calendar=cal)
        prev = a
    return p, codes


def _row(code, *, pct, conf=0.95, actual=None):
    return {"activity_code": code, "pct": pct, "confidence": conf,
            "provenance_uri": f"manual://pm/{code}", "source_system": "manual",
            "actual_duration_days": actual}


def _token(tenant="acme", role="owner"):
    return jwt.encode({"sub": "pm", "role": role, "tenant": tenant, "projects": []}, SECRET, algorithm="HS256")


def _prior():
    return bayes.NIG(mu=10.0, kappa=1.0, alpha=3.0, beta=20.0)


# --------------------------------------------------------------------------- engine / contract
def test_high_confidence_actuals_flow_to_reforecast_baseline_untouched():
    from scheduling_platform import importer
    proj, codes = _chain()
    st = progress.ProgressStore()
    before_hash = importer.network_version_hash(proj)

    p = progress.open_period(st, project_id=proj.id, status_date=dt.date(2026, 6, 20), by="pm")
    assert p.state == "open"
    # every activity complete but each overran 10 -> 15 working days (a real slip to forecast)
    obs = progress.enter_actuals(st, project_id=proj.id, status_ts=dt.datetime(2026, 6, 20, 9, 0),
                                 rows=[_row(c, pct=1.0, actual=15) for c in codes], by="pm")
    assert all(o.review_state == "accepted" for o in obs)
    assert st.activity_pct["A"] == pytest.approx(1.0)

    actuals = progress.reforecast_actuals(st, proj)
    assert actuals["A"]["pct"] == pytest.approx(1.0) and actuals["A"]["actual"] == pytest.approx(15)

    res = reforecast.reforecast(proj, actuals, prior=_prior(), seed=0)
    assert res.p50 > len(codes) * 10, "an all-overrun update must push the forecast finish out"
    assert importer.network_version_hash(proj) == before_hash, "re-forecast must not touch the baseline"


def test_low_confidence_actuals_route_to_review_not_applied():
    proj, codes = _chain()
    st = progress.ProgressStore()
    progress.open_period(st, project_id=proj.id, status_date=dt.date(2026, 6, 20), by="pm")
    obs = progress.enter_actuals(st, project_id=proj.id, status_ts=dt.datetime(2026, 6, 20, 9, 0),
                                 rows=[_row("A", pct=0.5, conf=0.30)], by="pm")
    assert obs[0].review_state == "pending_review"
    assert "A" not in st.activity_pct or st.activity_pct.get("A", 0.0) == 0.0
    assert obs[0].id in {o.id for o in progress.review_queue(st, proj.id)}
    assert "A" not in progress.reforecast_actuals(st, proj)

    # human approval applies it
    progress.approve(st, obs[0].id, approver="qa")
    assert st.activity_pct["A"] == pytest.approx(0.5)


def test_period_close_is_immutable_and_records_closer():
    proj, codes = _chain()
    st = progress.ProgressStore()
    p = progress.open_period(st, project_id=proj.id, status_date=dt.date(2026, 6, 20), by="pm")
    progress.enter_actuals(st, project_id=proj.id, status_ts=dt.datetime(2026, 6, 20, 9, 0),
                           rows=[_row("A", pct=0.5)], by="pm")
    closed = progress.close_period(st, p.id, by="lead", at=dt.datetime(2026, 6, 21, 17, 0))
    assert closed.state == "closed" and closed.closed_by == "lead"

    # immutable: no more actuals into a closed period, and no double-close
    with pytest.raises(progress.PeriodError):
        progress.enter_actuals(st, project_id=proj.id, status_ts=dt.datetime(2026, 6, 22, 9, 0),
                               rows=[_row("B", pct=0.5)], by="pm")
    with pytest.raises(progress.PeriodError):
        progress.close_period(st, p.id, by="lead", at=dt.datetime(2026, 6, 22, 9, 0))


def test_one_open_period_and_monotonic_status_dates():
    proj, codes = _chain()
    st = progress.ProgressStore()
    p1 = progress.open_period(st, project_id=proj.id, status_date=dt.date(2026, 6, 20), by="pm")
    # a second open while one is open is refused
    with pytest.raises(progress.PeriodError):
        progress.open_period(st, project_id=proj.id, status_date=dt.date(2026, 6, 27), by="pm")
    progress.close_period(st, p1.id, by="lead", at=dt.datetime(2026, 6, 21, 9, 0))
    # the next period must advance past the last closed status date
    with pytest.raises(progress.PeriodError):
        progress.open_period(st, project_id=proj.id, status_date=dt.date(2026, 6, 13), by="pm")
    p2 = progress.open_period(st, project_id=proj.id, status_date=dt.date(2026, 6, 27), by="pm")
    hist = progress.period_history(st, proj.id)
    assert [h.sequence for h in hist] == [1, 2] and hist[0].id == p1.id and hist[1].id == p2.id


# --------------------------------------------------------------------------- API
def test_status_period_api_lifecycle_tenant_scoped_and_audited():
    store = api.InMemoryStore()
    proj, codes = _chain(tenant="acme")
    store.add_project(proj)
    client = TestClient(api.create_app(store=store, jwt_secret=SECRET))
    h = {"Authorization": f"Bearer {_token('acme')}"}

    # open
    r = client.post(f"/projects/{proj.id}/status-periods", json={"status_date": "2026-06-20"}, headers=h)
    assert r.status_code in (200, 201), r.text
    pid = r.json()["id"]

    # bulk actuals
    r = client.post(f"/projects/{proj.id}/status-periods/{pid}/actuals",
                    json={"rows": [_row("A", pct=1.0, actual=15), _row("B", pct=0.4, conf=0.30)]}, headers=h)
    assert r.status_code in (200, 202), r.text
    # low-confidence B is in the review queue
    rev = client.get(f"/projects/{proj.id}/progress/review", headers=h).json()
    assert any("B" in (o.get("candidate_activity") or []) for o in rev), "low-confidence row must queue for review"

    # cross-tenant cannot open/close/read
    hx = {"Authorization": f"Bearer {_token('globex')}"}
    assert client.post(f"/projects/{proj.id}/status-periods", json={"status_date": "2026-06-27"},
                       headers=hx).status_code == 403
    assert client.get(f"/projects/{proj.id}/status-periods", headers=hx).status_code == 403

    # close + audit
    assert client.post(f"/status-periods/{pid}/close", headers=h).status_code in (200, 202)
    audit = client.get(f"/audit?entity_id={proj.id}", headers=h).json()
    actions = {e["action"] for e in audit}
    assert {"status_period.open", "actuals.enter", "status_period.close"} <= actions

    # immutable after close: actuals POST now 409
    assert client.post(f"/projects/{proj.id}/status-periods/{pid}/actuals",
                       json={"rows": [_row("C", pct=0.5)]}, headers=h).status_code == 409
    # double close -> 409
    assert client.post(f"/status-periods/{pid}/close", headers=h).status_code == 409

    hist = client.get(f"/projects/{proj.id}/status-periods", headers=h).json()
    assert len(hist) == 1 and hist[0]["state"] == "closed"

    # cross-tenant cannot close another tenant's period by guessing its id; missing period -> 404
    assert client.post(f"/status-periods/{pid}/close", headers=hx).status_code == 403
    assert client.post(f"/status-periods/{uuid.uuid4()}/close", headers=h).status_code == 404


def test_closed_period_seals_the_legacy_progress_endpoint():
    """A project on the status-period cadence cannot ingest progress via the legacy /progress endpoint
    once its period is closed — closing a period genuinely seals the evidence store (the bypass fix)."""
    store = api.InMemoryStore()
    proj, codes = _chain(tenant="acme")
    store.add_project(proj)
    client = TestClient(api.create_app(store=store, jwt_secret=SECRET))
    h = {"Authorization": f"Bearer {_token('acme')}"}

    r = client.post(f"/projects/{proj.id}/status-periods", json={"status_date": "2026-06-20"}, headers=h)
    pid = r.json()["id"]
    legacy = {"source_system": "manual", "confidence": 0.95, "candidate_activity": ["A"],
              "provenance_uri": "manual://pm", "status_ts": "2026-06-20T09:00:00", "est_pct": 0.5}
    # while open, legacy ingestion is allowed
    assert client.post(f"/projects/{proj.id}/progress", json=legacy, headers=h).status_code == 202
    client.post(f"/status-periods/{pid}/close", headers=h)
    # after close (no open period), the legacy endpoint is refused — no progress can slip in
    assert client.post(f"/projects/{proj.id}/progress", json=legacy, headers=h).status_code == 409


def test_high_confidence_actuals_attribute_to_the_operator():
    proj, codes = _chain()
    st = progress.ProgressStore()
    progress.open_period(st, project_id=proj.id, status_date=dt.date(2026, 6, 20), by="pm")
    obs = progress.enter_actuals(st, project_id=proj.id, status_ts=dt.datetime(2026, 6, 20, 9, 0),
                                 rows=[_row("A", pct=1.0, actual=12)], by="alice")[0]
    tx = next(t for t in st.transformations if t.observation_id == obs.id)
    assert tx.applied_by == "manual:alice", "the entering operator must be recorded on the transformation"
