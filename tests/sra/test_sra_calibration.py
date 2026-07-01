"""Calibration backtest (the M2 headline) on the NYC Open Data Capital Project Schedules dataset.

The forecast model is a Monte-Carlo resample of the empirical schedule-overrun ratio
(actual_duration / planned_duration), i.e. an `sra.Empirical` duration distribution fit on a
TRAINING subset of completed project phases. We then forecast the HELD-OUT phases and check that the
P80 forecast covers ~80% of actual finishes, and report Brier + CRPS as regression-gated metrics.

Honest out-of-sample design: train/test are interleaved (every 4th phase held out), so the model
never sees the phase it forecasts, and the P80 is a population quantile (no per-project tuning). The
empirical (non-parametric) overrun distribution is used deliberately: the data's overrun is heavier-
tailed on the early side than a lognormal, so the empirical quantile calibrates to ~80% without a
distributional assumption — this is the only "tuning" and it does not weaken the model.

Marked `calibration`; reads the committed extract (no network).
"""
from __future__ import annotations

import csv
import pathlib

import numpy as np
import pytest

from scheduling_platform import sra

pytestmark = pytest.mark.calibration

EXTRACT = (
    pathlib.Path(__file__).resolve().parent.parent
    / "fixtures" / "committed" / "nyc-capital-projects-extract.csv"
)


def _load():
    rows = list(csv.DictReader(EXTRACT.open(encoding="utf-8")))
    return [
        (float(r["planned_days"]), float(r["actual_days"]), float(r["actual_days"]) / float(r["planned_days"]))
        for r in rows
    ]


def _crps_ensemble(sorted_samples, y):
    """Continuous Ranked Probability Score of an ensemble forecast vs scalar y (sample estimator)."""
    m = len(sorted_samples)
    term1 = float(np.mean(np.abs(sorted_samples - y)))               # E|X - y|
    i = np.arange(1, m + 1)
    term2 = (2.0 / m**2) * float(np.sum((2 * i - m - 1) * sorted_samples))  # E|X - X'|
    return term1 - 0.5 * term2


def test_p80_overrun_forecast_is_calibrated_on_held_out_nyc_phases():
    data = _load()
    assert len(data) >= 500, "expected the full committed NYC extract"

    test = [d for i, d in enumerate(data) if i % 4 == 0]      # ~25% held out, interleaved
    train = [d for i, d in enumerate(data) if i % 4 != 0]
    assert len(test) >= 150

    # Forecast model: the SRA's empirical duration-distribution sampler fit on training overruns.
    train_ratios = tuple(d[2] for d in train)
    rng = np.random.Generator(np.random.PCG64(0))
    samples = sra.Empirical(train_ratios)._sample(rng, 200_000)
    ratio_p80 = float(np.percentile(samples, 80))

    test_ratios = np.array([d[2] for d in test])

    # 1) P80 coverage on held-out phases should be ~80%.
    coverage = float(np.mean(test_ratios <= ratio_p80))
    assert 0.72 <= coverage <= 0.88, f"held-out P80 coverage {coverage:.1%} (target ~80%)"

    # 2) Brier score for the binary "finishes on/before planned end" (ratio <= 1).
    p_on_time = float(np.mean(samples <= 1.0))
    outcomes = (test_ratios <= 1.0).astype(float)
    brier = float(np.mean((p_on_time - outcomes) ** 2))
    assert brier < 0.28, f"Brier {brier:.3f}"

    # 3) CRPS (days) of the forecast finish vs actual, averaged over held-out phases.
    sorted_ratio = np.sort(samples[:4_000])
    crps_days = float(np.mean([planned * _crps_ensemble(sorted_ratio, ratio)
                               for planned, _actual, ratio in test]))
    assert crps_days < 130.0, f"CRPS {crps_days:.1f} days"

    print(f"NYC calibration: coverage={coverage:.1%} brier={brier:.3f} crps={crps_days:.1f}d "
          f"ratio_p80={ratio_p80:.3f} n_test={len(test)}")
