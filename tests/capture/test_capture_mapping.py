"""Mapping math: the existing element_activity_map (ADR 0007) → zone-level aggregation (LBMS) →
activity %C_a = Σ(w·I_detected·q_quality) / Σ(w). Defective elements lower the activity %C.
RED until capture exists.
"""
from __future__ import annotations

import pytest

pytest.importorskip("open3d", reason="capture extra (open3d) not installed")

from scheduling_platform import capture

pytestmark = pytest.mark.golden


def _det(guid, q, *, detected=True, conf=0.95):
    return capture.Detection(bim_guid=guid, detected=detected, quality=q, coverage=1.0,
                             confidence=conf, state=capture.VERIFIED_ACCEPTABLE if detected else capture.NOT_DETECTED)


def test_activity_pct_is_weighted_by_map_weight():
    entries = [
        capture.MapEntry(bim_guid="W1", activity_code="A", weight=2.0, zone="L1"),
        capture.MapEntry(bim_guid="W2", activity_code="A", weight=1.0, zone="L1"),
        capture.MapEntry(bim_guid="W3", activity_code="A", weight=1.0, zone="L1"),
    ]
    dets = {"W1": _det("W1", 1.0), "W3": _det("W3", 1.0)}     # W2 unobserved → not in the dict
    pct = capture.aggregate_pct(entries, dets)
    assert pct["A"] == pytest.approx((2 * 1.0 + 1 * 0.0 + 1 * 1.0) / 4.0)   # 0.75


def test_defective_element_lowers_activity_pct():
    entries = [capture.MapEntry(bim_guid=g, activity_code="A", weight=1.0) for g in ("W1", "W2")]
    good = capture.aggregate_pct(entries, {"W1": _det("W1", 1.0), "W2": _det("W2", 1.0)})
    defective = capture.aggregate_pct(entries, {"W1": _det("W1", 1.0), "W2": _det("W2", 0.5)})
    assert good["A"] == pytest.approx(1.0)
    assert defective["A"] < good["A"]                        # never inflates past the defect-reduced credit
    assert defective["A"] == pytest.approx(0.75)


def test_zone_level_aggregation_lbms():
    entries = [
        capture.MapEntry(bim_guid="W1", activity_code="A", weight=1.0, zone="L1"),
        capture.MapEntry(bim_guid="W2", activity_code="A", weight=1.0, zone="L2"),
    ]
    dets = {"W1": _det("W1", 1.0), "W2": _det("W2", 0.0, detected=False)}
    by_zone = capture.aggregate_zone_pct(entries, dets)
    assert by_zone["L1"] == pytest.approx(1.0)
    assert by_zone["L2"] == pytest.approx(0.0)


def test_aggregate_skips_activities_with_zero_total_weight():
    # no entries / all-zero weights must not divide by zero
    assert capture.aggregate_pct([], {}) == {}
