"""Contract: deterministic given seed; each option carries provenance (the decisions behind it).
Options are scenario artifacts, never a baseline (ADR 0001). RED until pareto is implemented.
"""
from __future__ import annotations

import pytest

from scheduling_platform import pareto

pytestmark = pytest.mark.contract


def _inst():
    return pareto.OptioneeringInstance(
        modes=(
            (pareto.CostMode(3, 1.0), pareto.CostMode(1, 4.0)),
            (pareto.CostMode(2, 1.0), pareto.CostMode(1, 3.0)),
        ),
        successors=((1,), ()),
    )


def test_frontier_is_deterministic_given_seed():
    a = pareto.pareto_frontier(_inst(), objectives=("time", "cost"), seed=3)
    b = pareto.pareto_frontier(_inst(), objectives=("time", "cost"), seed=3)
    assert [(o.time, o.cost, o.modes) for o in a] == [(o.time, o.cost, o.modes) for o in b]


def test_each_option_carries_decision_provenance():
    options = pareto.pareto_frontier(_inst(), objectives=("time", "cost"), seed=0)
    for o in options:
        assert o.provenance.get("engine")
        assert o.provenance.get("decisions") == list(o.modes)  # the mode choices that produced it
        assert o.provenance.get("objectives") == ["time", "cost"]
