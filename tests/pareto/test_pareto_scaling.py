"""GREEN-phase coverage: the peak-resource objective, the NSGA search path (large decision space),
and the serial-SGS evaluator — paths the golden/property/contract exercise only via the benchmark.
"""
from __future__ import annotations

import pytest

from _pareto import is_nondominated_set, to_rcpsp
from scheduling_platform import pareto, rcpsp

pytestmark = pytest.mark.property


def test_peak_objective_respects_capacity():
    # Three parallel activities sharing a cap-2 resource; (time, cost, peak) frontier.
    inst = pareto.OptioneeringInstance(
        modes=(
            (pareto.CostMode(2, 1.0, (2,)), pareto.CostMode(4, 1.0, (1,))),
            (pareto.CostMode(2, 1.0, (2,)),),
            (pareto.CostMode(2, 1.0, (2,)),),
        ),
        successors=((), (), ()),
        capacities=(2,),
    )
    opts = pareto.pareto_frontier(inst, objectives=("time", "cost", "peak"), seed=0)
    assert opts
    assert is_nondominated_set([(o.time, o.cost, o.peak_resource) for o in opts])
    for o in opts:
        assert o.peak_resource <= 2
        assert rcpsp.solve_rcpsp(to_rcpsp(inst, o.modes), time_limit_s=5.0).makespan == o.time


def test_large_decision_space_uses_nsga():
    n = 13  # 2^13 = 8192 combos > the exhaustive limit -> NSGA search
    modes = tuple((pareto.CostMode(3, 1.0), pareto.CostMode(1, 3.0)) for _ in range(n))
    successors = tuple((i + 1,) if i < n - 1 else () for i in range(n))
    inst = pareto.OptioneeringInstance(modes=modes, successors=successors)
    opts = pareto.pareto_frontier(inst, objectives=("time", "cost"), seed=0,
                                  population=16, generations=10)
    assert opts
    assert opts[0].provenance["method"] == "NSGA"
    assert is_nondominated_set([(o.time, o.cost) for o in opts])


def test_serial_sgs_evaluator_is_resource_feasible():
    inst = pareto.OptioneeringInstance(
        modes=(
            (pareto.CostMode(2, 1.0, (2,)), pareto.CostMode(3, 1.0, (1,))),
            (pareto.CostMode(2, 1.0, (2,)),),
        ),
        successors=((), ()),
        capacities=(2,),
    )
    opts = pareto.pareto_frontier(inst, objectives=("time", "cost"), seed=0, evaluator="sgs")
    assert opts
    for o in opts:
        assert o.peak_resource <= 2  # the serial-SGS schedule never exceeds capacity
