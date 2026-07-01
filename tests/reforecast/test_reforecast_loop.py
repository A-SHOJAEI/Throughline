"""Loop test (M5 headline): on a synthetic ground-truth project the reforecaster's P50 converges to the
known as-built finish, and the baseline is provably untouched. RED until scheduling_platform.reforecast.
"""
from __future__ import annotations

import pytest

from _reforecast import chain, prior
from scheduling_platform import reforecast

pytestmark = pytest.mark.contract


def _p50_offset(res):
    return res.percentiles["p50"]


def test_p50_converges_to_known_as_built_finish_and_baseline_untouched():
    project, codes = chain(n=4, dur=10)            # baseline finish offset = 40 wd
    overrun = 1.3
    true_actual = 10 * overrun                     # 13 wd per activity
    true_finish = len(codes) * true_actual         # 52 wd along the chain
    baseline_durations = [a.duration_days for a in project.activities]

    actuals, p50s, prev = {}, [], None
    for c in codes:                                # complete one activity per step at its true actual
        actuals[c] = {"pct": 1.0, "actual": true_actual}
        res = reforecast.reforecast(project, actuals, prior=prior(), prev=prev, seed=0)
        prev = res
        p50s.append(_p50_offset(res))

    # at full completion every duration is known → P50 == the true as-built finish (within tolerance)
    assert abs(p50s[-1] - true_finish) <= 2.0
    # the forecast moved OUT from the baseline toward the overrun as evidence accrued (monotone-ish)
    assert p50s[-1] > 40.0
    assert p50s[-1] >= p50s[0]
    # the contractual baseline is provably untouched (ADR 0001)
    assert [a.duration_days for a in project.activities] == baseline_durations


def test_reforecast_is_forecast_only_and_carries_observation_provenance():
    project, codes = chain(n=3, dur=10)
    res = reforecast.reforecast(project, {"A": {"pct": 1.0, "actual": 14}}, prior=prior(), seed=0)
    assert res.provenance["forecast_only"] is True
    assert "A" in res.provenance["observations"]      # provenance back to the moving observation
