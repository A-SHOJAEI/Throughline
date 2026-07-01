"""Property (Hypothesis): activity %C stays in [0,1]; the applied actuals timeline does not regress
without an explicit correction; review_state transitions are valid. RED until progress exists.
"""
from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from _progress import obs_data, store
from scheduling_platform import progress

pytestmark = pytest.mark.property


@settings(max_examples=40, deadline=None)
@given(pcts=st.lists(st.floats(min_value=0, max_value=1, allow_nan=False), min_size=1, max_size=8))
def test_pct_in_range_and_applied_timeline_does_not_regress(pcts):
    s = store()
    applied = []
    for pct in pcts:
        progress.ingest(s, **obs_data(confidence=0.95, candidate_activity=["A"], est_pct=pct))
        cur = progress.activity_pct(s)["A"]
        assert 0.0 <= cur <= 1.0
        applied.append(cur)
    assert applied == sorted(applied)   # non-decreasing: no silent regression without a correction


def test_correction_event_may_reduce_percent_complete():
    s = store()
    progress.ingest(s, **obs_data(confidence=0.95, candidate_activity=["A"], est_pct=0.8))
    assert progress.activity_pct(s)["A"] == 0.8
    progress.ingest(s, **obs_data(confidence=0.95, candidate_activity=["A"], est_pct=0.5, correction=True))
    assert progress.activity_pct(s)["A"] == 0.5   # an explicit correction is allowed to regress


def test_review_state_transitions_are_valid():
    s = store()
    accepted = progress.ingest(s, **obs_data(confidence=0.95))   # auto-applied
    with pytest.raises(progress.InvalidReviewTransition):
        progress.approve(s, accepted.id, approver="pm")          # cannot approve an already-applied obs
    pending = progress.ingest(s, **obs_data(confidence=0.3))
    progress.reject(s, pending.id, approver="pm")
    with pytest.raises(progress.InvalidReviewTransition):
        progress.approve(s, pending.id, approver="pm")           # cannot approve a rejected obs
