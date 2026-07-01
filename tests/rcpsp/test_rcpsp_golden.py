"""Golden: small hand-verifiable RCPSP instances with known optima. RED until rcpsp is implemented."""
from __future__ import annotations

import pytest

from _rcpsp import is_feasible
from scheduling_platform import rcpsp

pytestmark = pytest.mark.golden


def test_shared_resource_forces_serialization():
    # source 0 -> {1,2} -> sink 3. Jobs 1 and 2 each need the only unit of a cap-1 resource, so they
    # cannot overlap and must run back-to-back: makespan 2+3 = 5, though the critical path is only 3.
    inst = rcpsp.RcpspInstance(
        durations=(0, 2, 3, 0),
        successors=((1, 2), (3,), (3,), ()),
        demands=((0,), (1,), (1,), (0,)),
        capacities=(1,),
    )
    sched = rcpsp.solve_rcpsp(inst, time_limit_s=10.0)
    assert sched.status == "optimal"
    assert sched.makespan == 5
    assert rcpsp.critical_path_length(inst) == 3
    assert is_feasible(inst, sched.starts)


def test_pure_precedence_chain_is_unaffected_by_ample_resources():
    inst = rcpsp.RcpspInstance(
        durations=(3, 2), successors=((1,), ()), demands=((1,), (1,)), capacities=(5,),
    )
    sched = rcpsp.solve_rcpsp(inst, time_limit_s=5.0)
    assert sched.makespan == 5  # 3 then 2; resource never binds
    assert sched.status == "optimal"
    assert sched.makespan == rcpsp.critical_path_length(inst)


def test_mrcpsp_selects_modes_under_a_nonrenewable_budget():
    # Job0 -> Job1. Job0 has a fast/expensive mode (dur 3, non-renewable 5) and a slow/cheap one
    # (dur 5, non-renewable 2). The non-renewable budget of 3 forbids the fast mode, forcing dur 5,
    # so makespan = 5 + 2 = 7 (the fast mode would have given 5).
    inst = rcpsp.MultiModeInstance(
        modes=(
            (rcpsp.Mode(3, (0,), (5,)), rcpsp.Mode(5, (0,), (2,))),
            (rcpsp.Mode(2, (0,), (0,)),),
        ),
        successors=((1,), ()),
        capacities=(1,),
        nonrenewable_capacities=(3,),
    )
    sched = rcpsp.solve_mrcpsp(inst, time_limit_s=10.0)
    assert sched.status == "optimal"
    assert sched.makespan == 7
