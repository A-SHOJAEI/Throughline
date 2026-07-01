"""PSPLIB regression (the headline correctness proof): each committed J30 instance must solve to
its PUBLISHED optimal makespan, with CP-SAT proving optimality. The published optima are an
independent oracle (a wrong resource/precedence model would prove-optimal a different makespan and
fail here). RED until scheduling_platform.rcpsp is implemented.
"""
from __future__ import annotations

import pytest

from _rcpsp import OPTIMA, PSPLIB_DIR, is_feasible
from scheduling_platform import rcpsp

pytestmark = pytest.mark.golden


@pytest.mark.parametrize("name", sorted(OPTIMA))
def test_j30_solves_to_published_optimum(name):
    instance = rcpsp.parse_psplib(PSPLIB_DIR / f"{name}.sm")
    schedule = rcpsp.solve_rcpsp(instance, objective="makespan", time_limit_s=30.0)

    assert schedule.status == "optimal", f"{name}: status {schedule.status}"
    assert schedule.makespan == OPTIMA[name], f"{name}: got {schedule.makespan}, optimum {OPTIMA[name]}"
    assert is_feasible(instance, schedule.starts), f"{name}: schedule violates precedence/resources"
    assert schedule.makespan >= rcpsp.critical_path_length(instance)
