# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Time-cost trade-off + multi-objective Pareto optioneering (Roadmap Phase 3, §5.2; ADR 0003).

Turns single-objective RCPSP into optioneering: a Pareto frontier over (time, cost, peak resource).
The decision space is one mode per activity; each candidate is evaluated by an RCPSP solve (exact,
reusing solve_rcpsp) for small spaces, or a fast serial-SGS proxy under pymoo NSGA-II/NSGA-III for
large spaces. Small spaces are enumerated exhaustively (exact + deterministic). Options are scenario
artifacts, never a baseline (ADR 0001).
"""
from __future__ import annotations

import itertools
from collections import deque
from dataclasses import dataclass

import numpy as np

from . import rcpsp

_EXHAUSTIVE_LIMIT = 4096  # decision-space size below which we enumerate (exact frontier)
_SGS_ACTIVITY_LIMIT = 60  # above this many activities, evaluate with the serial-SGS proxy


@dataclass(frozen=True)
class CostMode:
    duration: int
    cost: float
    demands: tuple = ()


@dataclass(frozen=True)
class OptioneeringInstance:
    modes: tuple             # modes[i] = tuple of CostMode for activity i
    successors: tuple
    capacities: tuple = ()   # renewable resource capacities

    @property
    def num_activities(self) -> int:
        return len(self.modes)


@dataclass(frozen=True)
class Option:
    time: int
    cost: float
    peak_resource: int
    modes: tuple             # chosen mode index per activity
    provenance: dict


def _decode(instance, modes):
    n = len(modes)
    nres = len(instance.capacities)
    durations = tuple(instance.modes[i][modes[i]].duration for i in range(n))
    demands = tuple(
        tuple((instance.modes[i][modes[i]].demands[r] if r < len(instance.modes[i][modes[i]].demands) else 0)
              for r in range(nres))
        for i in range(n)
    )
    return durations, demands


def _peak(durations, demands, capacities, starts):
    n = len(durations)
    horizon = max((starts[i] + durations[i] for i in range(n)), default=0)
    peak = 0
    for r in range(len(capacities)):
        for t in range(horizon):
            used = sum(demands[i][r] for i in range(n) if starts[i] <= t < starts[i] + durations[i])
            peak = max(peak, used)
    return peak


def _serial_sgs(durations, successors, demands, capacities):
    """Serial schedule-generation scheme: greedy earliest-feasible start in topo order (fast proxy)."""
    n = len(durations)
    preds = [[] for _ in range(n)]
    for i in range(n):
        for j in successors[i]:
            preds[j].append(i)
    indeg = [len(preds[j]) for j in range(n)]
    queue = deque(j for j in range(n) if indeg[j] == 0)
    order = []
    while queue:
        u = queue.popleft()
        order.append(u)
        for v in successors[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                queue.append(v)
    horizon = sum(durations) + 1
    nres = len(capacities)
    usage = np.zeros((nres, horizon + 1), dtype=np.int64)
    starts = [0] * n
    for u in order:
        est = max((starts[p] + durations[p] for p in preds[u]), default=0)
        d = durations[u]
        t = est
        while True:
            ok = all(np.all(usage[r, t:t + d] + demands[u][r] <= capacities[r])
                     for r in range(nres) if demands[u][r] > 0)
            if ok:
                break
            t += 1
        starts[u] = t
        for r in range(nres):
            if demands[u][r] > 0:
                usage[r, t:t + d] += demands[u][r]
    makespan = max((starts[i] + durations[i] for i in range(n)), default=0)
    return tuple(starts), makespan


def _evaluate(instance, modes, use_sgs, time_limit_s):
    durations, demands = _decode(instance, modes)
    cost = sum(instance.modes[i][modes[i]].cost for i in range(len(modes)))
    if use_sgs:
        starts, makespan = _serial_sgs(durations, instance.successors, demands, instance.capacities)
    else:
        ri = rcpsp.RcpspInstance(durations, instance.successors, demands, instance.capacities)
        sched = rcpsp.solve_rcpsp(ri, time_limit_s=time_limit_s)
        starts, makespan = sched.starts, sched.makespan
    return makespan, float(cost), _peak(durations, demands, instance.capacities, starts)


def _objtuple(metrics, objectives):
    time, cost, peak = metrics
    table = {"time": time, "cost": cost, "peak": peak}
    return tuple(table[o] for o in objectives)


def _nondominated(evaluated, objectives):
    """evaluated: list of ((time,cost,peak), modes). Return non-dominated, deduped by objective tuple."""
    pts = [_objtuple(m, objectives) for m, _ in evaluated]
    keep = []
    for i in range(len(evaluated)):
        dominated = any(
            i != j
            and all(b <= a for a, b in zip(pts[i], pts[j]))
            and any(b < a for a, b in zip(pts[i], pts[j]))
            for j in range(len(evaluated))
        )
        if not dominated:
            keep.append(i)
    seen, uniq = set(), []
    for i in keep:
        if pts[i] not in seen:
            seen.add(pts[i])
            uniq.append(evaluated[i])
    return uniq


def _nsga(instance, objectives, seed, population, generations, time_limit_s, use_sgs):
    from pymoo.algorithms.moo.nsga2 import NSGA2
    from pymoo.algorithms.moo.nsga3 import NSGA3
    from pymoo.core.problem import ElementwiseProblem
    from pymoo.operators.crossover.sbx import SBX
    from pymoo.operators.mutation.pm import PM
    from pymoo.operators.repair.rounding import RoundingRepair
    from pymoo.operators.sampling.rnd import IntegerRandomSampling
    from pymoo.optimize import minimize
    from pymoo.util.ref_dirs import get_reference_directions

    n = instance.num_activities
    cache = {}

    class _Problem(ElementwiseProblem):
        def __init__(self):
            super().__init__(n_var=n, n_obj=len(objectives), xl=0,
                             xu=np.array([len(instance.modes[i]) - 1 for i in range(n)]), vtype=int)

        def _evaluate(self, x, out, *args, **kwargs):
            modes = tuple(int(round(v)) for v in x)
            metrics = cache.get(modes) or cache.setdefault(modes, _evaluate(instance, modes, use_sgs, time_limit_s))
            out["F"] = list(_objtuple(metrics, objectives))

    if len(objectives) <= 2:
        algo = NSGA2(pop_size=population, sampling=IntegerRandomSampling(),
                     crossover=SBX(prob=0.9, eta=15, repair=RoundingRepair()),
                     mutation=PM(eta=20, repair=RoundingRepair()), eliminate_duplicates=True)
    else:
        ref = get_reference_directions("energy", len(objectives), population, seed=seed)
        algo = NSGA3(ref_dirs=ref, sampling=IntegerRandomSampling(),
                     crossover=SBX(prob=0.9, eta=15, repair=RoundingRepair()),
                     mutation=PM(eta=20, repair=RoundingRepair()), eliminate_duplicates=True)
    minimize(_Problem(), algo, ("n_gen", generations), seed=seed, verbose=False)
    return [(metrics, modes) for modes, metrics in cache.items()]


def pareto_frontier(instance, *, objectives=("time", "cost"), seed=0, population=40,
                    generations=40, time_limit_s=10.0, evaluator="auto") -> list:
    n = instance.num_activities
    combos = 1
    for i in range(n):
        combos *= len(instance.modes[i])
        if combos > _EXHAUSTIVE_LIMIT:
            break

    # Search: exhaustive for small decision spaces (exact + deterministic), else pymoo NSGA.
    # Evaluator: exact solve_rcpsp, or the fast serial-SGS proxy for many activities / when forced.
    use_sgs = evaluator == "sgs" or (evaluator == "auto" and n > _SGS_ACTIVITY_LIMIT)
    if combos <= _EXHAUSTIVE_LIMIT:
        ranges = [range(len(instance.modes[i])) for i in range(n)]
        evaluated = [(_evaluate(instance, modes, use_sgs, time_limit_s), modes)
                     for modes in itertools.product(*ranges)]
    else:
        evaluated = _nsga(instance, objectives, seed, population, generations, time_limit_s, use_sgs)

    front = _nondominated(evaluated, objectives)
    options = [
        Option(time=m[0], cost=m[1], peak_resource=m[2], modes=modes,
               provenance={"engine": "scheduling_platform.pareto",
                           "method": "NSGA" if combos > _EXHAUSTIVE_LIMIT else "exhaustive",
                           "objectives": list(objectives), "decisions": list(modes), "seed": seed})
        for m, modes in front
    ]
    return sorted(options, key=lambda o: (o.time, o.cost, o.peak_resource))
