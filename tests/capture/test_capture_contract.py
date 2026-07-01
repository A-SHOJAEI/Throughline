"""Contract (ADR 0001/0004/0007): every capture-derived observation carries confidence + provenance
(a capture-frame pointer); a low-confidence observation (e.g. a registration below the gate) routes to
the human review queue and does NOT touch the schedule; the pipeline reads the map/model by value and
never writes an authoring entity or a baseline. RED until capture exists.
"""
from __future__ import annotations

import datetime as dt
import uuid

import pytest

pytest.importorskip("open3d", reason="capture extra (open3d) not installed")

from scheduling_platform import capture, progress
from scheduling_platform import models as M

pytestmark = pytest.mark.contract

CAPTURE_URI = "capture://scan-2026-06-15/frame-0012.ply"


def _project():
    p = M.Project(id=uuid.uuid4(), name="P", data_date=dt.date(2026, 6, 1), status="active")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=[True] * 7, exceptions=[])
    for code, dur in [("A", 10), ("B", 5)]:
        M.Activity(id=uuid.uuid4(), project=p, source_code=code, name=code, duration_days=dur, calendar=cal)
    return p


def _det(guid, q, conf=0.95):
    return capture.Detection(bim_guid=guid, detected=True, quality=q, coverage=1.0, confidence=conf,
                             state=capture.VERIFIED_ACCEPTABLE)


def _entries():
    return [capture.MapEntry(bim_guid="W1", activity_code="A", weight=1.0, zone="L1")]


def _good_registration():
    return capture.RegistrationResult(fitness=0.95, inlier_rmse=0.01, transformation=None,
                                      confirmed=True, confidence=0.95)


def test_every_observation_carries_confidence_and_capture_provenance():
    obs = capture.to_observations(_entries(), {"W1": _det("W1", 1.0)}, project_id=uuid.uuid4(),
                                  status_ts=dt.datetime(2026, 6, 15, 9, 0), provenance_uri=CAPTURE_URI,
                                  registration=_good_registration())
    assert obs and all(o["provenance_uri"] == CAPTURE_URI for o in obs)
    for o in obs:
        assert 0.0 <= o["confidence"] <= 1.0
        assert o["candidate_activity"] == ["A"]
        assert 0.0 <= o["est_pct"] <= 1.0
        assert "W1" in o["implicated_guid"]


def test_high_confidence_capture_applies_through_ingest():
    s = progress.ProgressStore()
    obs = capture.to_observations(_entries(), {"W1": _det("W1", 1.0)}, project_id=uuid.uuid4(),
                                  status_ts=dt.datetime(2026, 6, 15, 9, 0), provenance_uri=CAPTURE_URI,
                                  registration=_good_registration())
    for o in obs:
        progress.ingest(s, **o)
    assert progress.activity_pct(s)["A"] == pytest.approx(1.0)


def test_below_gate_registration_routes_to_review_not_the_schedule():
    s = progress.ProgressStore()
    poor = capture.RegistrationResult(fitness=0.4, inlier_rmse=0.09, transformation=None,
                                      confirmed=False, confidence=0.4)
    obs = capture.to_observations(_entries(), {"W1": _det("W1", 1.0)}, project_id=uuid.uuid4(),
                                  status_ts=dt.datetime(2026, 6, 15, 9, 0), provenance_uri=CAPTURE_URI,
                                  registration=poor)
    for o in obs:
        result = progress.ingest(s, **o)
        assert result.review_state == "pending_review"      # below the confidence gate → human review
    assert progress.activity_pct(s).get("A", 0.0) == 0.0     # schedule untouched until approved


def test_partially_observed_activity_is_uncertain_and_routes_to_review():
    # Activity A maps two elements but the capture only observed one (W2 was never seen). The emitted
    # %C is partial AND the confidence must reflect that incompleteness — it must NOT auto-apply a
    # half-evidenced actual as if it were certain (review finding: confidence must track observation
    # completeness the same way est_pct does).
    s = progress.ProgressStore()
    entries = [capture.MapEntry(bim_guid="W1", activity_code="A", weight=1.0),
               capture.MapEntry(bim_guid="W2", activity_code="A", weight=1.0)]
    obs = capture.to_observations(entries, {"W1": _det("W1", 1.0)}, project_id=uuid.uuid4(),
                                  status_ts=dt.datetime(2026, 6, 15, 9, 0), provenance_uri=CAPTURE_URI,
                                  registration=_good_registration())
    assert obs and obs[0]["est_pct"] == pytest.approx(0.5)     # only W1 of {W1,W2} observed
    for o in obs:
        assert progress.ingest(s, **o).review_state == "pending_review"
    assert progress.activity_pct(s).get("A", 0.0) == 0.0       # not auto-applied


def test_activity_with_no_captured_evidence_is_not_emitted():
    # If the capture says nothing about an activity (none of its elements were detected at all), we
    # emit no observation — never a fabricated 0%-complete "evidence" record.
    entries = [capture.MapEntry(bim_guid="W1", activity_code="A", weight=1.0),
               capture.MapEntry(bim_guid="W9", activity_code="B", weight=1.0)]
    obs = capture.to_observations(entries, {"W1": _det("W1", 1.0)}, project_id=uuid.uuid4(),
                                  status_ts=dt.datetime(2026, 6, 15, 9, 0), provenance_uri=CAPTURE_URI,
                                  registration=_good_registration())
    codes = {o["candidate_activity"][0] for o in obs}
    assert "A" in codes and "B" not in codes                   # B had zero captured evidence


def test_pipeline_never_writes_an_authoring_entity_or_baseline():
    p = _project()
    durations = {a.source_code: a.duration_days for a in p.activities}
    entries = _entries()
    dets = {"W1": _det("W1", 1.0)}
    capture.aggregate_pct(entries, dets)
    capture.to_observations(entries, dets, project_id=p.id, status_ts=dt.datetime(2026, 6, 15, 9, 0),
                            provenance_uri=CAPTURE_URI, registration=_good_registration())
    # authoring (the canonical activities) is untouched — capture lives in a separate evidence path
    assert {a.source_code: a.duration_days for a in p.activities} == durations
