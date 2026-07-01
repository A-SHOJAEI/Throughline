"""Golden: manual actuals on a small project produce the expected earned value (the EV input the EVM
endpoint will consume) and a chronological timeline. RED until progress exists.
"""
from __future__ import annotations

import datetime as dt

import pytest

from _progress import obs_data, project, store
from scheduling_platform import progress

pytestmark = pytest.mark.golden


def test_manual_actuals_produce_expected_earned_value():
    p = project()   # budgets (duration-days): A=10, B=5, C=8
    s = store()
    progress.ingest(s, **obs_data(project_id=p.id, candidate_activity=["A"], est_pct=1.0))
    progress.ingest(s, **obs_data(project_id=p.id, candidate_activity=["B"], est_pct=0.5))
    ev = progress.earned_value(p, progress.activity_pct(s))
    assert ev == 1.0 * 10 + 0.5 * 5 + 0.0 * 8   # 12.5 earned activity-days


def test_timeline_orders_actual_events_chronologically():
    p = project()
    s = store()
    progress.ingest(s, **obs_data(project_id=p.id, candidate_activity=["B"], est_pct=0.5,
                                  status_ts=dt.datetime(2026, 6, 20)))
    progress.ingest(s, **obs_data(project_id=p.id, candidate_activity=["A"], est_pct=0.5,
                                  status_ts=dt.datetime(2026, 6, 10)))
    tl = progress.timeline(s, p.id)
    assert [e.activity_code for e in tl] == ["A", "B"]   # sorted by status date
