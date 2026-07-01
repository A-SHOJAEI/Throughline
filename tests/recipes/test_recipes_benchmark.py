"""Benchmark: enumerate + solve N scenarios within bounded time using warm starts, ranking on the
Pareto frontier. Gated under coverage. RED until scheduling_platform.recipes is implemented.
"""
from __future__ import annotations

import time

import pytest

from scheduling_platform import recipes

pytestmark = pytest.mark.benchmark

BUDGET_S = 30.0


def _under_coverage() -> bool:
    try:
        import coverage

        return coverage.Coverage.current() is not None
    except Exception:
        return False


def test_enumerate_and_solve_scenarios_bounded_time():
    recipe = recipes.Recipe(
        name="bench",
        tasks=(
            recipes.TaskTemplate("pour", base_duration=0, work_per_unit=1.0, resource="crew"),
            recipes.TaskTemplate("cure", base_duration=2, work_per_unit=0.0, resource="crew"),
        ),
        parameters={
            "crew": (1, 2, 3),
            "zone_order": (("A", "B"), ("B", "A")),
            "shift": (1, 2),
        },  # 3 x 2 x 2 = 12 scenarios
        productivity=1.0,
    )
    elements = (recipes.Element("A", 12), recipes.Element("B", 8))

    t0 = time.perf_counter()
    options = recipes.generate(recipe, elements, objectives=("time", "cost"), seed=0, time_limit_s=BUDGET_S)
    elapsed = time.perf_counter() - t0

    assert len(options) >= 1
    if not _under_coverage():
        assert elapsed < BUDGET_S, f"recipe optioneering took {elapsed:.1f}s (budget {BUDGET_S:.0f}s)"
