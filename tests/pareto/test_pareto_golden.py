"""Golden: a small time-cost problem with a hand-computed efficient frontier. RED until
scheduling_platform.pareto is implemented.
"""
from __future__ import annotations

import pytest

from scheduling_platform import pareto

pytestmark = pytest.mark.golden


def test_time_cost_frontier_matches_hand_computed():
    # Series A -> B. A: (dur 3, cost 1) or (dur 1, cost 4); B: (dur 2, cost 1) or (dur 1, cost 3).
    # makespan = durA + durB, cost = costA + costB. The four mode combos are all Pareto-efficient:
    #   (5,2) (4,4) (3,5) (2,7).
    inst = pareto.OptioneeringInstance(
        modes=(
            (pareto.CostMode(3, 1.0), pareto.CostMode(1, 4.0)),
            (pareto.CostMode(2, 1.0), pareto.CostMode(1, 3.0)),
        ),
        successors=((1,), ()),
    )
    options = pareto.pareto_frontier(inst, objectives=("time", "cost"), seed=0)
    assert {(o.time, o.cost) for o in options} == {(5, 2.0), (4, 4.0), (3, 5.0), (2, 7.0)}


def test_a_dominated_mode_is_never_returned():
    # A single activity with a dominated middle mode (dur 4, cost 5) — worse on both axes than
    # (dur 4, cost 2). The frontier is the two efficient points only.
    inst = pareto.OptioneeringInstance(
        modes=((pareto.CostMode(4, 2.0), pareto.CostMode(4, 5.0), pareto.CostMode(2, 6.0)),),
        successors=((),),
    )
    options = pareto.pareto_frontier(inst, objectives=("time", "cost"), seed=0)
    assert {(o.time, o.cost) for o in options} == {(4, 2.0), (2, 6.0)}
