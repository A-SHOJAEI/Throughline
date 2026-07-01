"""Benchmark: bounded-time Pareto generation for a moderate (~200-activity) network across three
objectives (time, cost, peak resource) -> NSGA-III with a fast serial-SGS evaluator. The EA is an
async job, so the budget is generous. Gated under coverage. RED until pareto is implemented.
"""
from __future__ import annotations

import time

import pytest

from scheduling_platform import pareto

pytestmark = pytest.mark.benchmark

N = 200
BUDGET_S = 40.0


def _under_coverage() -> bool:
    try:
        import coverage

        return coverage.Coverage.current() is not None
    except Exception:
        return False


def test_pareto_generation_bounded_time_at_200_activities():
    modes = tuple(
        (pareto.CostMode(3, 1.0, (1,)), pareto.CostMode(1, 4.0, (2,))) for _ in range(N)
    )
    successors = tuple((i + 1,) if (i % 20 != 19) else () for i in range(N))  # 10 chains of 20
    inst = pareto.OptioneeringInstance(modes=modes, successors=successors, capacities=(20,))

    t0 = time.perf_counter()
    options = pareto.pareto_frontier(
        inst, objectives=("time", "cost", "peak"), seed=0,
        population=24, generations=15, time_limit_s=BUDGET_S,
    )
    elapsed = time.perf_counter() - t0

    assert len(options) >= 1
    # mutually non-dominated across the 3 objectives
    objs = [(o.time, o.cost, o.peak_resource) for o in options]
    for i in range(len(objs)):
        for j in range(len(objs)):
            if i != j:
                assert not (all(a <= b for a, b in zip(objs[i], objs[j]))
                            and any(a < b for a, b in zip(objs[i], objs[j])))
    if not _under_coverage():
        assert elapsed < BUDGET_S + 10.0
