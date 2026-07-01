"""Helpers for the Pareto tests: domination checks + an independent decode to an RcpspInstance."""
from __future__ import annotations

from scheduling_platform import rcpsp


def dominates(a, b) -> bool:
    """True iff objective vector a dominates b (minimization: all <=, at least one <)."""
    return all(x <= y for x, y in zip(a, b)) and any(x < y for x, y in zip(a, b))


def is_nondominated_set(points) -> bool:
    pts = list(points)
    return not any(i != j and dominates(pts[i], pts[j]) for i in range(len(pts)) for j in range(len(pts)))


def to_rcpsp(instance, modes):
    """Single-mode RcpspInstance for a chosen mode index per activity (independent of the EA layer)."""
    n = len(modes)
    nres = len(instance.capacities)
    durations = tuple(instance.modes[i][modes[i]].duration for i in range(n))
    demands = tuple(
        tuple((instance.modes[i][modes[i]].demands[r] if r < len(instance.modes[i][modes[i]].demands) else 0)
              for r in range(nres))
        for i in range(n)
    )
    return rcpsp.RcpspInstance(
        durations=durations, successors=instance.successors, demands=demands, capacities=instance.capacities
    )
