"""Progress API: submit (manual/capture) + review queue + approve (HITL), role-scoped. Below-threshold
observations queue and never touch the schedule until approved. RED until the endpoints exist.
"""
from __future__ import annotations

import pytest

from _api import auth, make_app, make_authed, mint

pytestmark = pytest.mark.contract


def _payload(**over):
    base = {"source_system": "capture", "confidence": 0.4, "est_pct": 0.6,
            "candidate_activity": ["A"], "provenance_uri": "capture://walk/2026-06-15",
            "status_ts": "2026-06-15T09:00:00"}
    base.update(over)
    return base


def test_submit_below_threshold_queues_then_approve_applies():
    client, ids, h = make_authed()   # controls = an authorized approver
    pid = ids["project"]
    sub = client.post(f"/projects/{pid}/progress", headers=h, json=_payload())
    assert sub.status_code == 202
    obs_id = sub.json()["id"]
    assert sub.json()["review_state"] == "pending_review"

    assert any(o["id"] == obs_id for o in client.get(f"/projects/{pid}/progress/review", headers=h).json())
    assert client.get(f"/projects/{pid}/progress/timeline", headers=h).json() == []   # not applied

    approved = client.post(f"/progress/{obs_id}/approve", headers=h, json={})
    assert approved.status_code == 200
    tl = client.get(f"/projects/{pid}/progress/timeline", headers=h).json()
    assert tl and tl[0]["activity_code"] == "A" and tl[0]["pct_complete"] == 0.6


def test_high_confidence_applies_without_review():
    client, ids, h = make_authed()
    pid = ids["project"]
    sub = client.post(f"/projects/{pid}/progress", headers=h, json=_payload(confidence=0.95, est_pct=0.4))
    assert sub.json()["review_state"] == "accepted"
    assert client.get(f"/projects/{pid}/progress/timeline", headers=h).json()[0]["pct_complete"] == 0.4


def test_scheduler_may_submit_but_not_approve():
    client, ids = make_app()
    pid = ids["project"]
    sched = auth(mint(role="scheduler", projects=[pid]))
    sub = client.post(f"/projects/{pid}/progress", headers=sched, json=_payload())
    assert sub.status_code == 202                      # submit allowed
    obs_id = sub.json()["id"]
    assert client.post(f"/progress/{obs_id}/approve", headers=sched, json={}).status_code == 403


def test_progress_requires_scope():
    client, ids = make_app()
    import uuid
    other = auth(mint(role="controls", projects=[uuid.uuid4()]))
    assert client.post(f"/projects/{ids['project']}/progress", headers=other, json=_payload()).status_code == 403
