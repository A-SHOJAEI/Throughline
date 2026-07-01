# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""V2 — second independent calibration source. The same P80 overrun-ratio backtest as the NYC source #1,
run on a DISTINCT NYC capital-program dataset (Capital Projects Dashboard — Citywide Budget & Schedule,
fb86-vt7u, project-level forecast-vs-actual completion). Both sources calibrating to ~80% is evidence the
forecast model isn't a quirk of one dataset/methodology. Reads the committed extract (no network)."""
from __future__ import annotations

import csv
import pathlib

import numpy as np
import pytest

from scheduling_platform import sra

pytestmark = pytest.mark.calibration

EXTRACT = (pathlib.Path(__file__).resolve().parent.parent / "fixtures" / "committed"
           / "nyc-citywide-schedule-extract.csv")


def test_p80_overrun_forecast_is_calibrated_on_a_second_independent_source():
    rows = list(csv.DictReader(EXTRACT.open(encoding="utf-8")))
    data = [(float(r["planned_days"]), float(r["actual_days"]),
             float(r["actual_days"]) / float(r["planned_days"])) for r in rows]
    assert len(data) >= 500, "expected the full committed citywide extract"
    test = [d for i, d in enumerate(data) if i % 4 == 0]      # interleaved hold-out (no leakage)
    train = [d for i, d in enumerate(data) if i % 4 != 0]
    assert len(test) >= 150

    rng = np.random.Generator(np.random.PCG64(0))
    samples = sra.Empirical(tuple(d[2] for d in train))._sample(rng, 200_000)
    ratio_p80 = float(np.percentile(samples, 80))
    test_ratios = np.array([d[2] for d in test])

    coverage = float(np.mean(test_ratios <= ratio_p80))       # ~80% on a SECOND dataset
    assert 0.72 <= coverage <= 0.88, f"held-out P80 coverage {coverage:.1%} on source #2 (target ~80%)"
    p_on_time = float(np.mean(samples <= 1.0))
    brier = float(np.mean((p_on_time - (test_ratios <= 1.0).astype(float)) ** 2))
    assert brier < 0.28, f"Brier {brier:.3f} on source #2"
