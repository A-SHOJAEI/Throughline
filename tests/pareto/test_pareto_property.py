"""Property invariants (Hypothesis): the returned set is mutually non-dominated and every option is
RCPSP-feasible with the reported makespan; the time-extreme option equals the unconstrained RCPSP
optimum. RED until scheduling_platform.pareto is implemented.
"""
from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from _pareto import is_nondominated_set, to_rcpsp
from scheduling_platform import pareto, rcpsp

pytestmark = pytest.mark.property


@st.composite
def tct_instances(draw):
    n = draw(st.integers(min_value=2, max_value=4))
    modes = []
    for _ in range(n):
        k = draw(st.integers(min_value=1, max_value=3))
        modes.append(tuple(
            pareto.CostMode(draw(st.integers(1, 6)), float(draw(st.integers(1, 10)))) for _ in range(k)
        ))
    successors = tuple(tuple(j for j in range(i + 1, n) if draw(st.booleans())) for i in range(n))
    return pareto.OptioneeringInstance(modes=tuple(modes), successors=successors)


@settings(max_examples=20, deadline=None)
@given(tct_instances())
def test_returned_set_is_nondominated_and_feasible(inst):
    options = pareto.pareto_frontier(inst, objectives=("time", "cost"), seed=1,
                                     population=16, generations=12)
    assert is_nondominated_set([(o.time, o.cost) for o in options])
    for o in options:
        sched = rcpsp.solve_rcpsp(to_rcpsp(inst, o.modes), time_limit_s=5.0)
        assert sched.feasible
        assert sched.makespan == o.time  # the reported time is the real RCPSP makespan


def test_time_extreme_equals_unconstrained_rcpsp_optimum():
    inst = pareto.OptioneeringInstance(
        modes=(
            (pareto.CostMode(5, 1.0), pareto.CostMode(2, 6.0)),
            (pareto.CostMode(4, 1.0), pareto.CostMode(1, 5.0)),
            (pareto.CostMode(3, 1.0), pareto.CostMode(2, 4.0)),
        ),
        successors=((1,), (2,), ()),  # chain
    )
    options = pareto.pareto_frontier(inst, objectives=("time", "cost"), seed=0)
    fastest = tuple(min(range(len(inst.modes[i])), key=lambda k: inst.modes[i][k].duration)
                    for i in range(len(inst.modes)))
    optimum = rcpsp.solve_rcpsp(to_rcpsp(inst, fastest), time_limit_s=5.0).makespan
    assert min(o.time for o in options) == optimum  # = 2+1+2 = 5
