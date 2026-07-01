"""Contract: every observation carries provenance + confidence; below-threshold observations enter the
review queue and never touch the schedule until approved; approval emits a traceable ActualEvent + a
recorded transformation; authoring is never overwritten (ADR 0001/0005/0007). RED until progress exists.
"""
from __future__ import annotations

import pytest

from _progress import obs_data, project, store
from scheduling_platform import progress

pytestmark = pytest.mark.contract


def test_observation_requires_provenance_and_confidence():
    s = store()
    with pytest.raises(ValueError):
        progress.ingest(s, **{**obs_data(), "provenance_uri": ""})
    with pytest.raises(ValueError):
        progress.ingest(s, **{**obs_data(), "confidence": None})


def test_out_of_range_percent_complete_and_confidence_are_rejected():
    # %C and confidence must be in [0,1] — a malformed actual must be refused, not silently clamped,
    # so it can never corrupt the EVM earned-value input (review finding).
    s = store()
    with pytest.raises(ValueError):
        progress.ingest(s, **obs_data(est_pct=1.5))
    with pytest.raises(ValueError):
        progress.ingest(s, **obs_data(est_pct=-0.2))
    with pytest.raises(ValueError):
        progress.ingest(s, **obs_data(est_pct=-0.3, correction=True))   # corrections are bounded too
    with pytest.raises(ValueError):
        progress.ingest(s, **obs_data(confidence=1.4))


def test_below_threshold_enters_review_and_does_not_update_schedule():
    s = store()
    obs = progress.ingest(s, **obs_data(confidence=0.4, candidate_activity=["A"], est_pct=0.6))
    assert obs.review_state == "pending_review"
    assert obs in progress.review_queue(s, obs.project_id)
    assert progress.timeline(s, obs.project_id) == []        # no ActualEvent
    assert progress.activity_pct(s).get("A", 0.0) == 0.0     # schedule untouched


def test_high_confidence_applies_directly():
    s = store()
    obs = progress.ingest(s, **obs_data(confidence=0.95, candidate_activity=["A"], est_pct=0.5))
    assert obs.review_state == "accepted"
    assert progress.activity_pct(s)["A"] == 0.5


def test_approval_emits_traceable_actual_event_and_transformation():
    s = store()
    obs = progress.ingest(s, **obs_data(confidence=0.4, candidate_activity=["A"], est_pct=0.6))
    ae = progress.approve(s, obs.id, approver="pm")
    assert ae.activity_code == "A" and ae.pct_complete == 0.6
    assert ae in progress.timeline(s, obs.project_id)
    # the transformation linking observation -> actual event is recorded (ADR 0001)
    assert any(t.observation_id == obs.id and t.actual_event_id == ae.id and t.applied_by == "pm"
               for t in s.transformations)
    assert obs.review_state == "approved"


def test_authoring_is_never_overwritten():
    p = project()
    durations = {a.source_code: a.duration_days for a in p.activities}
    s = store()
    obs = progress.ingest(s, **obs_data(project_id=p.id, confidence=0.95, candidate_activity=["A"], est_pct=1.0))
    progress.earned_value(p, progress.activity_pct(s))
    # the canonical activities (authoring) are untouched — progress lives in a separate evidence store
    assert {a.source_code: a.duration_days for a in p.activities} == durations
    assert obs.review_state == "accepted"
