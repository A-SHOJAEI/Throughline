"""Property invariants (Hypothesis): a returned schedule violates no precedence and no resource
capacity at any time step, and the makespan is at least the critical-path length (resources can
only delay). RED until scheduling_platform.rcpsp is implemented.
"""
from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from _rcpsp import is_feasible
from scheduling_platform import rcpsp

pytestmark = pytest.mark.property


@st.composite
def rcpsp_instances(draw):
    n = draw(st.integers(min_value=3, max_value=7))
    durations = tuple(draw(st.integers(min_value=1, max_value=6)) for _ in range(n))
    successors = []
    for i in range(n):
        succ = tuple(j for j in range(i + 1, n) if draw(st.booleans()))  # forward edges -> DAG
        successors.append(succ)
    cap = draw(st.integers(min_value=2, max_value=6))
    demands = tuple((draw(st.integers(min_value=0, max_value=cap)),) for _ in range(n))  # each <= cap
    return rcpsp.RcpspInstance(
        durations=durations, successors=tuple(successors), demands=demands, capacities=(cap,)
    )


@settings(max_examples=30, deadline=None)
@given(rcpsp_instances())
def test_solution_is_feasible_and_respects_critical_path(inst):
    sched = rcpsp.solve_rcpsp(inst, time_limit_s=5.0)
    assert sched.feasible
    assert is_feasible(inst, sched.starts)              # no precedence / no capacity violation
    assert sched.makespan >= rcpsp.critical_path_length(inst)
