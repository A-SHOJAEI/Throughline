"""Registration gates (§7.5): voxel → FPFH → RANSAC → point-to-plane ICP must recover a known
transform and gate as-built confirmation on fitness > 0.6 AND inlier_rmse < 3 cm; below gate carries a
low confidence and is NOT auto-confirmed. RED until scheduling_platform.capture exists.
Synthetic + deterministic (CI-gating); the real public-data numbers live in the slow test.
"""
from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("open3d", reason="capture extra (open3d) not installed")

from _capture import apply_transform, corner_cloud, rotation_xyz

from scheduling_platform import capture

pytestmark = pytest.mark.golden


def test_registration_recovers_known_transform_and_passes_gates():
    src = corner_cloud(seed=0)
    R = rotation_xyz(0.05, 0.10, 0.08)
    t = np.array([0.30, -0.20, 0.10])
    tgt = apply_transform(src, R, t, noise=0.002, seed=1)   # +2 mm sensor noise

    res = capture.register(src, tgt, voxel=0.03, seed=0)
    assert res.fitness > capture.FITNESS_GATE          # > 0.6
    assert res.inlier_rmse < capture.RMSE_GATE          # < 3 cm
    assert res.confirmed is True
    assert 0.0 <= res.confidence <= 1.0
    # Known-transform recovery, measured robustly: the SOLVED transform must ACT like the known (R,t) on
    # the cloud (mean point error within the rmse gate). Comparing the raw translation column is brittle
    # — RANSAC trades small rotation against translation — so we check agreement on the points themselves.
    solved = np.asarray(res.transformation)
    src_via_solved = src @ solved[:3, :3].T + solved[:3, 3]
    src_via_known = src @ R.T + t
    assert np.linalg.norm(src_via_solved - src_via_known, axis=1).mean() < capture.RMSE_GATE


def test_below_gate_is_flagged_not_confirmed():
    src = corner_cloud(seed=0)
    R = rotation_xyz(0.05, 0.10, 0.08)
    t = np.array([0.30, -0.20, 0.10])
    tgt = apply_transform(src, R, t, noise=0.12, seed=1)    # 12 cm noise → cannot align under 3 cm

    res = capture.register(src, tgt, voxel=0.03, seed=0)
    assert res.confirmed is False                           # rmse gate not met → not auto-confirmed
    assert res.inlier_rmse >= capture.RMSE_GATE
    assert res.confidence < 1.0
