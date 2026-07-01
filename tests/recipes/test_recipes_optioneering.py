"""Optioneering: generate() enumerates -> validates -> (warm-started) solves -> scores -> Pareto-ranks
a recipe's scenario grid, returning a non-dominated set of Options. Each option carries scenario
provenance and is a scenario artifact, never a baseline (ADR 0001). GREEN-phase coverage of the
generate/score/peak path the golden/property/contract exercise only via the benchmark.
"""
from __future__ import annotations

import pytest

from _recipes import sample_elements, sample_recipe
from scheduling_platform import recipes

pytestmark = pytest.mark.golden


def _nondominated(options, keys):
    def vec(o):
        return tuple({"time": o.time, "cost": o.cost, "peak": o.peak_resource}[k] for k in keys)

    for a in options:
        for b in options:
            va, vb = vec(a), vec(b)
            if va != vb:
                dominated = all(x <= y for x, y in zip(vb, va)) and any(x < y for x, y in zip(vb, va))
                assert not dominated, (va, vb)


def test_generate_returns_a_nondominated_time_cost_frontier():
    options = recipes.generate(sample_recipe(), sample_elements(),
                               objectives=("time", "cost"), seed=0, time_limit_s=10.0)
    assert len(options) >= 1
    _nondominated(options, ("time", "cost"))
    for o in options:
        assert o.time >= 1 and o.cost > 0
        assert o.provenance["recipe"] == "concrete-pour"
        assert o.provenance["artifact"] == "scenario"      # ADR 0001 — never a baseline
        assert set(o.scenario.params) == {"crew", "zone_order"}
    # frontier is sorted by the objective vector
    assert [o.time for o in options] == sorted(o.time for o in options)


def test_generate_with_peak_objective_scores_resource_usage():
    options = recipes.generate(sample_recipe(), sample_elements(),
                               objectives=("time", "cost", "peak"), seed=0, time_limit_s=10.0)
    assert len(options) >= 1
    _nondominated(options, ("time", "cost", "peak"))
    for o in options:
        assert o.peak_resource >= 1   # at least one crew is active at the peak
