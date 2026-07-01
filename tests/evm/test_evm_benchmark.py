"""Benchmark: the full metric set across a 200-period project within budget
(docs/specs/evm-earned-schedule.md). Gated under coverage. RED until scheduling_platform.evm.
"""
from __future__ import annotations

import time

import numpy as np
import pytest

from scheduling_platform import evm

pytestmark = pytest.mark.benchmark

PERIODS = 200
BUDGET_S = 0.5


def _under_coverage() -> bool:
    try:
        import coverage

        return coverage.Coverage.current() is not None
    except Exception:
        return False


def test_full_metric_timeseries_under_budget():
    pv = [float(x) for x in np.cumsum(np.full(PERIODS, 50.0))]  # BAC = 10_000

    t0 = time.perf_counter()
    for p in range(1, PERIODS + 1):
        ev = 0.95 * pv[p - 1]  # slightly behind plan each period
        evm.evm(pv, ev=ev, ac=ev * 1.05, period=p)
        evm.earned_schedule(pv, ev_now=ev, at=p)
    elapsed = time.perf_counter() - t0

    if not _under_coverage():
        assert elapsed < BUDGET_S, f"EVM timeseries took {elapsed * 1000:.0f}ms (budget {BUDGET_S * 1000:.0f}ms)"
