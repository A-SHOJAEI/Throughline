"""Resource leveling: smooth the resource histogram within a makespan bound, with zero capacity
violations and a lower resource moment than a peaky schedule. RED until rcpsp is implemented.
"""
from __future__ import annotations

import pytest

from _rcpsp import is_feasible, resource_moment
from scheduling_platform import rcpsp

pytestmark = pytest.mark.golden


def _levelable():
    # Critical chain D1(3)->D2(3) sets makespan 6 with no demand. Two free activities A,B (dur 3,
    # demand 2 each, cap 4) can either pile up (usage 4 over 3 periods -> moment 48) or spread out
    # (usage 2 over 6 periods -> moment 24). Leveling must find the smooth schedule.
    return rcpsp.RcpspInstance(
        durations=(3, 3, 3, 3),
        successors=((1,), (), (), ()),  # D1->D2; A, B free
        demands=((0,), (0,), (2,), (2,)),
        capacities=(4,),
    )


def test_leveling_minimizes_the_resource_moment_within_makespan_bound():
    inst = _levelable()
    base = rcpsp.solve_rcpsp(inst, objective="makespan", time_limit_s=10.0)
    assert base.makespan == 6

    leveled = rcpsp.level_resources(inst, makespan_bound=base.makespan, time_limit_s=10.0)
    assert is_feasible(inst, leveled.starts)              # zero capacity violations
    assert leveled.makespan <= base.makespan              # within the makespan bound
    assert resource_moment(inst, leveled.starts) == 24.0  # the minimal (fully spread) moment
    assert resource_moment(inst, leveled.starts) <= resource_moment(inst, base.starts)
