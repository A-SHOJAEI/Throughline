"""Public-data accuracy validation (ADR 0004 — validate on public Scan-to-BIM data, no job site).

OPT-IN and NOT CI-gating: marked `slow` and SKIPS unless a real scan subset has been fetched into
tests/fixtures/scan/ (see its SOURCES.md). When present it produces the DOCUMENTED registration numbers
for the phase exit report — honest real numbers, whatever they are. Run with: pytest -m slow.
"""
from __future__ import annotations

import glob
import os

import numpy as np
import pytest

pytest.importorskip("open3d", reason="capture extra (open3d) not installed")
import open3d as o3d  # noqa: E402

from scheduling_platform import capture  # noqa: E402

pytestmark = pytest.mark.slow

FIX = os.path.join(os.path.dirname(__file__), os.pardir, "fixtures", "scan")


def _pairs():
    src = sorted(glob.glob(os.path.join(FIX, "*source*.ply")) + glob.glob(os.path.join(FIX, "*src*.ply")))
    tgt = sorted(glob.glob(os.path.join(FIX, "*target*.ply")) + glob.glob(os.path.join(FIX, "*tgt*.ply")))
    return list(zip(src, tgt))


def test_public_subset_registration_meets_gates():
    pairs = _pairs()
    if not pairs:
        pytest.skip("no public scan fixture in tests/fixtures/scan/ — see its SOURCES.md to fetch one")
    rows = []
    for sp, tp in pairs:
        src = np.asarray(o3d.io.read_point_cloud(sp).points)
        tgt = np.asarray(o3d.io.read_point_cloud(tp).points)
        res = capture.register(src, tgt, voxel=0.05, seed=0)
        rows.append((os.path.basename(sp), res.fitness, res.inlier_rmse, res.confirmed))
        # gates per spec §7.5 — these are the documented numbers for the exit report
        assert res.fitness > capture.FITNESS_GATE
        assert res.inlier_rmse < capture.RMSE_GATE
    print("\npublic-data registration:")
    for name, fit, rmse, ok in rows:
        print(f"  {name:32s} fitness={fit:.3f} inlier_rmse={rmse*100:.2f}cm confirmed={ok}")
