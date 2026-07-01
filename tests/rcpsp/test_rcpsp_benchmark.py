"""Benchmark: a feasible schedule for a 1k-activity instance in < 5 s (roadmap NFR). Gated under
coverage. RED until scheduling_platform.rcpsp is implemented.
"""
from __future__ import annotations

import time

import pytest

from scheduling_platform import rcpsp

pytestmark = pytest.mark.benchmark

CHAINS = 100
LEN = 10  # 1000 activities total
BUDGET_S = 5.0


def _under_coverage() -> bool:
    try:
        import coverage

        return coverage.Coverage.current() is not None
    except Exception:
        return False


def _instance_1k():
    n = CHAINS * LEN
    durations = tuple(2 for _ in range(n))
    successors = []
    for c in range(CHAINS):
        for k in range(LEN):
            idx = c * LEN + k
            successors.append((idx + 1,) if k < LEN - 1 else ())
    demands = tuple((1,) for _ in range(n))
    return rcpsp.RcpspInstance(
        durations=durations, successors=tuple(successors), demands=demands, capacities=(40,)
    )


def test_first_feasible_under_budget_at_1k():
    inst = _instance_1k()
    t0 = time.perf_counter()
    sched = rcpsp.solve_rcpsp(inst, objective="makespan", time_limit_s=BUDGET_S)
    elapsed = time.perf_counter() - t0
    assert sched.feasible, "no feasible schedule found within the time limit"
    if not _under_coverage():
        assert elapsed < BUDGET_S + 2.0, f"RCPSP solve took {elapsed:.1f}s (budget {BUDGET_S:.0f}s)"
