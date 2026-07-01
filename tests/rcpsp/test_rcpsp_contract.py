"""Contract: deterministic given seed/params + time limit; carries provenance; never mutates its
input (solutions are scenario artifacts, never a baseline — ADR 0001). RED until rcpsp is implemented.
"""
from __future__ import annotations

import pytest

from scheduling_platform import rcpsp

pytestmark = pytest.mark.contract


def _inst():
    return rcpsp.RcpspInstance(
        durations=(0, 2, 3, 4, 0),
        successors=((1, 2), (3,), (3,), (4,), ()),
        demands=((0,), (2,), (2,), (1,), (0,)),
        capacities=(3,),
    )


def test_solve_is_deterministic_and_carries_provenance():
    a = rcpsp.solve_rcpsp(_inst(), time_limit_s=10.0, seed=7)
    b = rcpsp.solve_rcpsp(_inst(), time_limit_s=10.0, seed=7)
    assert a.makespan == b.makespan
    assert a.starts == b.starts
    assert a.provenance == b.provenance
    assert a.provenance.get("engine")
    assert a.provenance.get("solver") == "CP-SAT"
    assert a.provenance.get("seed") == 7


def test_solve_does_not_mutate_the_instance():
    inst = _inst()
    snapshot = (inst.durations, inst.successors, inst.demands, inst.capacities)
    rcpsp.solve_rcpsp(inst, time_limit_s=5.0)
    assert (inst.durations, inst.successors, inst.demands, inst.capacities) == snapshot
