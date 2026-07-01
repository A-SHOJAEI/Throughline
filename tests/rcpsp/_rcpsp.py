"""Helpers for the RCPSP tests: committed PSPLIB J30 fixtures, their published optima, and an
independent feasibility checker (so the tests verify a returned schedule without trusting the solver).
"""
from __future__ import annotations

import pathlib

PSPLIB_DIR = pathlib.Path(__file__).resolve().parent.parent / "fixtures" / "psplib"

# Published optimal makespans for PSPLIB J30 (Kolisch & Sprecher) — taken from the J30
# branch-and-bound results table (P. Stuckey, U. Melbourne) and independently re-verified to
# PROVEN optimality with OR-Tools CP-SAT during fixture curation. See fixtures/psplib/SOURCES.md.
OPTIMA = {
    "j301_1": 43, "j301_2": 47, "j301_3": 47, "j301_4": 62, "j301_5": 39,
    "j302_1": 38, "j302_2": 51, "j303_1": 72,
}


def is_feasible(instance, starts) -> bool:
    """True iff `starts` violates no precedence and no renewable-resource capacity at any time step.

    Independent of the solver: works on any object exposing durations / successors / demands /
    capacities (all 0-indexed, integer offset space).
    """
    n = len(instance.durations)
    dur = instance.durations
    for i in range(n):  # precedence: a successor cannot start before its predecessor finishes
        for j in instance.successors[i]:
            if starts[j] < starts[i] + dur[i]:
                return False
    horizon = max((starts[i] + dur[i] for i in range(n)), default=0)
    for r, cap in enumerate(instance.capacities):  # resource capacity at every time unit
        for t in range(horizon):
            used = sum(instance.demands[i][r] for i in range(n) if starts[i] <= t < starts[i] + dur[i])
            if used > cap:
                return False
    return True


def resource_moment(instance, starts) -> float:
    """Sum of squared per-period usage (the leveling objective; lower = smoother)."""
    n = len(instance.durations)
    dur = instance.durations
    horizon = max((starts[i] + dur[i] for i in range(n)), default=0)
    total = 0.0
    for r in range(len(instance.capacities)):
        for t in range(horizon):
            used = sum(instance.demands[i][r] for i in range(n) if starts[i] <= t < starts[i] + dur[i])
            total += used * used
    return total
