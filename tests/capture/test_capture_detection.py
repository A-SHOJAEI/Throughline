"""Element existence + tri-state credit. Coverage = points-within-τ / expected-sampled-surface;
"installed" if Coverage > θ AND the class is confirmed. Tri-state: visible-installed /
verified-acceptable / installed-but-defective, where a deviation beyond tolerance REDUCES earned credit
and never increases it. Element %-complete RMSE < 5% on completed elements. RED until capture exists.
"""
from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("open3d", reason="capture extra (open3d) not installed")

from _capture import covered_scene, plane_grid

from scheduling_platform import capture

pytestmark = pytest.mark.golden


def test_coverage_equals_observed_surface_fraction():
    el = plane_grid(20, 20)
    assert capture.coverage(el, covered_scene(el, fraction=1.0), tau=0.03) == pytest.approx(1.0, abs=0.01)
    assert capture.coverage(el, covered_scene(el, fraction=0.1), tau=0.03) == pytest.approx(0.1, abs=0.02)
    assert capture.coverage(el, np.empty((0, 3))) == 0.0


def test_detected_when_coverage_above_theta_and_class_confirmed():
    el = plane_grid(20, 20)
    d = capture.detect(bim_guid="W1", element_pts=el, scene_pts=covered_scene(el, 1.0),
                       ifc_class="IfcWall", theta=0.5)
    assert d.detected is True
    assert d.state == capture.VISIBLE_INSTALLED
    assert d.quality == 1.0


def test_not_detected_below_theta_or_when_classifier_rejects():
    el = plane_grid(20, 20)
    sparse = capture.detect(bim_guid="W1", element_pts=el, scene_pts=covered_scene(el, 0.1), theta=0.5)
    assert sparse.detected is False and sparse.state == capture.NOT_DETECTED and sparse.quality == 0.0
    # coverage is high but the semantic classifier rejects the class → not installed
    rejected = capture.detect(bim_guid="W1", element_pts=el, scene_pts=covered_scene(el, 1.0),
                              ifc_class="IfcWall", classifier=lambda **_: False, theta=0.5)
    assert rejected.detected is False and rejected.quality == 0.0


def test_tri_state_acceptable_vs_defective_reduces_credit():
    el = plane_grid(20, 20)
    scene = covered_scene(el, 1.0)
    acceptable = capture.detect(bim_guid="W1", element_pts=el, scene_pts=scene, deviation=0.005, tolerance=0.02)
    defective = capture.detect(bim_guid="W2", element_pts=el, scene_pts=scene, deviation=0.040, tolerance=0.02)
    assert acceptable.state == capture.VERIFIED_ACCEPTABLE and acceptable.quality == 1.0
    assert defective.state == capture.INSTALLED_DEFECTIVE
    # the defining contract: a defect REDUCES earned credit and never increases it
    assert 0.0 <= defective.quality < acceptable.quality
    assert defective.quality <= 1.0


def test_semantic_defect_downgrades_to_defective_and_reduces_credit():
    # A defect-segmentation model (capture2d-defect-*) reports a per-element defect severity; a real defect
    # downgrades an otherwise-clean element to INSTALLED_DEFECTIVE and reduces earned credit (never raises it).
    el = plane_grid(20, 20)
    scene = covered_scene(el, 1.0)
    clean = capture.detect(bim_guid="W1", element_pts=el, scene_pts=scene, deviation=0.0,
                           defect_severity=0.0, theta=0.5)
    cracked = capture.detect(bim_guid="W2", element_pts=el, scene_pts=scene, deviation=0.0,
                             defect_severity=0.6, defect_class="crack", theta=0.5)
    assert clean.state == capture.VERIFIED_ACCEPTABLE and clean.quality == 1.0   # geom ok + no defect
    assert cracked.state == capture.INSTALLED_DEFECTIVE
    assert cracked.quality == pytest.approx(0.4, abs=1e-6)                        # 1 - severity
    assert cracked.quality < clean.quality                                       # a defect REDUCES credit
    assert cracked.defect_class == "crack"                                       # provenance carried


def test_semantic_defect_and_geometric_deviation_take_worst_case():
    # both a geometric deviation AND a semantic defect → the worst (min) quality wins; stays defective.
    el = plane_grid(20, 20)
    scene = covered_scene(el, 1.0)
    d = capture.detect(bim_guid="W3", element_pts=el, scene_pts=scene, deviation=0.04, tolerance=0.02,
                       defect_severity=0.1, defect_class="spalling", theta=0.5)
    # geometric quality 0.02/0.04 = 0.5; semantic quality 1-0.1 = 0.9; min = 0.5
    assert d.state == capture.INSTALLED_DEFECTIVE and d.quality == pytest.approx(0.5, abs=1e-6)


def test_no_defect_signal_preserves_legacy_behavior():
    # defect_severity defaults to None → identical to the legacy geometric-only path (back-compat).
    el = plane_grid(20, 20)
    d = capture.detect(bim_guid="W", element_pts=el, scene_pts=covered_scene(el, 1.0), theta=0.5)
    assert d.state == capture.VISIBLE_INSTALLED and d.quality == 1.0 and d.defect_class is None


def test_completed_element_pct_rmse_under_5pct():
    # On completed (acceptable) elements the estimated completeness must track truth within 5%.
    el = plane_grid(20, 20)
    truths, estimates = [], []
    for frac in (1.0, 0.95, 0.9):                     # well-observed completed elements
        d = capture.detect(bim_guid="E", element_pts=el, scene_pts=covered_scene(el, frac),
                           deviation=0.0, tolerance=0.02, theta=0.5)
        truths.append(1.0)                            # ground truth: complete
        estimates.append(d.quality)                   # estimated earned credit
    rmse = float(np.sqrt(np.mean((np.array(truths) - np.array(estimates)) ** 2)))
    assert rmse < 0.05
