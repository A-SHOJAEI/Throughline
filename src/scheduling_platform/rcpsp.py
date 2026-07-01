# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""RCPSP / MRCPSP + resource leveling via OR-Tools CP-SAT (Roadmap Phase 3, §5.2; ADR 0003).

Resource-feasible scheduling in integer offset space (ADR 0002): an IntervalVar per activity, an
AddCumulative per renewable resource, precedence as end_i <= start_j, minimizing the makespan.
Multi-mode (MRCPSP) selects one optional interval per activity (AddExactlyOne) with non-renewable
budgets; resource leveling minimizes the resource moment within a makespan bound. Deterministic
given a seed; solutions are scenario artifacts, never a baseline (ADR 0001).
"""
from __future__ import annotations

import pathlib
import re
from collections import deque
from dataclasses import dataclass

from ortools.sat.python import cp_model


@dataclass(frozen=True)
class RcpspInstance:
    durations: tuple        # [n] integer durations
    successors: tuple       # [n] tuple of successor job indices (0-based) — precedence i -> succ
    demands: tuple          # [n] tuple of per-renewable-resource demands
    capacities: tuple       # [num_resources] renewable capacities

    @property
    def num_jobs(self) -> int:
        return len(self.durations)

    @property
    def num_resources(self) -> int:
        return len(self.capacities)


@dataclass(frozen=True)
class Mode:
    duration: int
    demands: tuple              # renewable demands per resource
    nonrenewable: tuple = ()    # non-renewable consumption per non-renewable resource


@dataclass(frozen=True)
class MultiModeInstance:
    modes: tuple                        # [n] tuple of Mode per job
    successors: tuple
    capacities: tuple                   # renewable
    nonrenewable_capacities: tuple = ()


@dataclass(frozen=True)
class Schedule:
    starts: tuple
    makespan: int
    objective_value: float
    status: str
    feasible: bool
    provenance: dict


_STATUS = {
    cp_model.OPTIMAL: "optimal",
    cp_model.FEASIBLE: "feasible",
    cp_model.INFEASIBLE: "infeasible",
    cp_model.MODEL_INVALID: "invalid",
    cp_model.UNKNOWN: "unknown",
}


def _configure(solver, time_limit_s, seed):
    solver.parameters.max_time_in_seconds = float(time_limit_s)
    solver.parameters.random_seed = int(seed)
    solver.parameters.num_search_workers = 8  # CP-SAT is reproducible given a fixed random_seed


def _provenance(objective, seed, time_limit_s, status, n, nres):
    return {
        "engine": "scheduling_platform.rcpsp",
        "solver": "CP-SAT",
        "seed": int(seed),
        "objective": objective,
        "time_limit_s": float(time_limit_s),
        "status": status,
        "num_jobs": n,
        "num_resources": nres,
    }


def parse_psplib(path) -> RcpspInstance:
    """Parse a PSPLIB single-mode `.sm` instance into an RcpspInstance (0-indexed jobs)."""
    text = pathlib.Path(path).read_text()
    njobs = int(re.search(r"jobs \(incl\. supersource/sink \):\s*(\d+)", text).group(1))
    nres = int(re.search(r"- renewable\s*:\s*(\d+)", text).group(1))
    lines = text.splitlines()

    successors = [() for _ in range(njobs)]
    i = next(k for k, ln in enumerate(lines) if ln.startswith("PRECEDENCE RELATIONS")) + 2
    for row in range(njobs):
        parts = lines[i + row].split()
        jobnr, nsucc = int(parts[0]), int(parts[2])
        successors[jobnr - 1] = tuple(int(x) - 1 for x in parts[3:3 + nsucc])

    durations = [0] * njobs
    demands = [()] * njobs
    i = next(k for k, ln in enumerate(lines) if ln.startswith("REQUESTS/DURATIONS")) + 3
    for row in range(njobs):
        parts = lines[i + row].split()
        jobnr = int(parts[0])
        durations[jobnr - 1] = int(parts[2])
        demands[jobnr - 1] = tuple(int(x) for x in parts[3:3 + nres])

    i = next(k for k, ln in enumerate(lines) if ln.startswith("RESOURCEAVAILABILITIES")) + 2
    capacities = tuple(int(x) for x in lines[i].split())
    return RcpspInstance(tuple(durations), tuple(successors), tuple(demands), capacities)


def critical_path_length(instance: RcpspInstance) -> int:
    """Longest path by duration over the precedence DAG (resource-free lower bound on the makespan)."""
    n = instance.num_jobs
    preds = [[] for _ in range(n)]
    for i in range(n):
        for j in instance.successors[i]:
            preds[j].append(i)
    indeg = [len(preds[j]) for j in range(n)]
    queue = deque(j for j in range(n) if indeg[j] == 0)
    ef = [0] * n
    while queue:
        u = queue.popleft()
        ef[u] = instance.durations[u] + max((ef[p] for p in preds[u]), default=0)
        for v in instance.successors[u]:
            indeg[v] -= 1
            if indeg[v] == 0:
                queue.append(v)
    return max(ef, default=0)


def solve_rcpsp(instance: RcpspInstance, *, objective="makespan", time_limit_s=10.0, seed=0,
                hint=None) -> Schedule:
    n = instance.num_jobs
    dur = instance.durations
    horizon = sum(dur) or 1
    model = cp_model.CpModel()
    starts = [model.NewIntVar(0, horizon, f"s{j}") for j in range(n)]
    ends = [model.NewIntVar(0, horizon, f"e{j}") for j in range(n)]
    intervals = [model.NewIntervalVar(starts[j], dur[j], ends[j], f"iv{j}") for j in range(n)]

    for i in range(n):
        for j in instance.successors[i]:
            model.Add(ends[i] <= starts[j])
    for r in range(instance.num_resources):
        sel = [j for j in range(n) if dur[j] > 0 and instance.demands[j][r] > 0]
        if sel:
            model.AddCumulative([intervals[j] for j in sel],
                                [instance.demands[j][r] for j in sel], instance.capacities[r])

    makespan = model.NewIntVar(0, horizon, "makespan")
    model.AddMaxEquality(makespan, ends)
    model.Minimize(makespan)

    # Optional warm start: seed the solver with a prior schedule's starts (a hint, not a constraint;
    # it speeds search without changing feasibility or the optimum). Used by recipe optioneering.
    if hint is not None:
        for j in range(min(n, len(hint))):
            model.AddHint(starts[j], int(hint[j]))

    solver = cp_model.CpSolver()
    _configure(solver, time_limit_s, seed)
    status_code = solver.Solve(model)
    status = _STATUS.get(status_code, "unknown")
    feasible = status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    starts_out = tuple(int(solver.Value(starts[j])) for j in range(n)) if feasible else ()
    mk = int(solver.Value(makespan)) if feasible else -1
    prov = _provenance(objective, seed, time_limit_s, status, n, instance.num_resources)
    return Schedule(starts_out, mk, float(mk), status, feasible, prov)


def _active_bool(model, start, end, t):
    """A reified bool: True iff the interval [start, end) covers time unit t (start <= t < end)."""
    after_start = model.NewBoolVar("")
    model.Add(start <= t).OnlyEnforceIf(after_start)
    model.Add(start > t).OnlyEnforceIf(after_start.Not())
    before_end = model.NewBoolVar("")
    model.Add(end > t).OnlyEnforceIf(before_end)
    model.Add(end <= t).OnlyEnforceIf(before_end.Not())
    active = model.NewBoolVar("")
    model.AddBoolAnd([after_start, before_end]).OnlyEnforceIf(active)
    model.AddBoolOr([after_start.Not(), before_end.Not()]).OnlyEnforceIf(active.Not())
    return active


def level_resources(instance: RcpspInstance, *, makespan_bound, time_limit_s=10.0, seed=0) -> Schedule:
    """Minimize the resource moment (sum of squared per-period usage) within a makespan bound."""
    n = instance.num_jobs
    dur = instance.durations
    bound = int(makespan_bound)
    model = cp_model.CpModel()
    starts = [model.NewIntVar(0, bound, f"s{j}") for j in range(n)]
    ends = [model.NewIntVar(0, bound, f"e{j}") for j in range(n)]
    intervals = [model.NewIntervalVar(starts[j], dur[j], ends[j], f"iv{j}") for j in range(n)]

    for i in range(n):
        for j in instance.successors[i]:
            model.Add(ends[i] <= starts[j])
    for j in range(n):
        model.Add(ends[j] <= bound)
    for r in range(instance.num_resources):
        sel = [j for j in range(n) if dur[j] > 0 and instance.demands[j][r] > 0]
        if sel:
            model.AddCumulative([intervals[j] for j in sel],
                                [instance.demands[j][r] for j in sel], instance.capacities[r])

    sq_terms = []
    for r in range(instance.num_resources):
        contributors = [j for j in range(n) if dur[j] > 0 and instance.demands[j][r] > 0]
        peak = sum(instance.demands[j][r] for j in contributors) or 1
        for t in range(bound):
            usage = model.NewIntVar(0, peak, "")
            model.Add(usage == sum(instance.demands[j][r] * _active_bool(model, starts[j], ends[j], t)
                                   for j in contributors))
            sq = model.NewIntVar(0, peak * peak, "")
            model.AddMultiplicationEquality(sq, usage, usage)
            sq_terms.append(sq)
    model.Minimize(sum(sq_terms))

    solver = cp_model.CpSolver()
    _configure(solver, time_limit_s, seed)
    status_code = solver.Solve(model)
    status = _STATUS.get(status_code, "unknown")
    feasible = status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    starts_out = tuple(int(solver.Value(starts[j])) for j in range(n)) if feasible else ()
    mk = max((starts_out[j] + dur[j] for j in range(n)), default=0) if feasible else -1
    prov = _provenance("min-moment-leveling", seed, time_limit_s, status, n, instance.num_resources)
    prov["makespan_bound"] = bound
    return Schedule(starts_out, mk, float(int(solver.ObjectiveValue())) if feasible else -1.0,
                    status, feasible, prov)


def solve_mrcpsp(instance: MultiModeInstance, *, time_limit_s=10.0, seed=0) -> Schedule:
    """Multi-mode RCPSP: choose one mode per job (AddExactlyOne) honoring renewable + non-renewable limits."""
    n = len(instance.modes)
    horizon = sum(max(mode.duration for mode in modes) for modes in instance.modes) or 1
    model = cp_model.CpModel()
    starts = [model.NewIntVar(0, horizon, f"s{j}") for j in range(n)]
    ends = [model.NewIntVar(0, horizon, f"e{j}") for j in range(n)]

    presence = {}
    mode_intervals = {}
    for j, modes in enumerate(instance.modes):
        literals = []
        for k, mode in enumerate(modes):
            lit = model.NewBoolVar(f"p_{j}_{k}")
            presence[(j, k)] = lit
            literals.append(lit)
            mode_intervals[(j, k)] = model.NewOptionalIntervalVar(
                starts[j], mode.duration, ends[j], lit, f"iv_{j}_{k}")
        model.AddExactlyOne(literals)

    for i in range(n):
        for j in instance.successors[i]:
            model.Add(ends[i] <= starts[j])

    for r in range(len(instance.capacities)):
        ivs, dems = [], []
        for j, modes in enumerate(instance.modes):
            for k, mode in enumerate(modes):
                if r < len(mode.demands) and mode.demands[r] > 0:
                    ivs.append(mode_intervals[(j, k)])
                    dems.append(mode.demands[r])
        if ivs:
            model.AddCumulative(ivs, dems, instance.capacities[r])

    for r in range(len(instance.nonrenewable_capacities)):
        terms = [mode.nonrenewable[r] * presence[(j, k)]
                 for j, modes in enumerate(instance.modes)
                 for k, mode in enumerate(modes)
                 if r < len(mode.nonrenewable) and mode.nonrenewable[r]]
        if terms:
            model.Add(sum(terms) <= instance.nonrenewable_capacities[r])

    makespan = model.NewIntVar(0, horizon, "makespan")
    model.AddMaxEquality(makespan, ends)
    model.Minimize(makespan)

    solver = cp_model.CpSolver()
    _configure(solver, time_limit_s, seed)
    status_code = solver.Solve(model)
    status = _STATUS.get(status_code, "unknown")
    feasible = status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE)
    starts_out = tuple(int(solver.Value(starts[j])) for j in range(n)) if feasible else ()
    mk = int(solver.Value(makespan)) if feasible else -1
    prov = _provenance("makespan-mrcpsp", seed, time_limit_s, status, n, len(instance.capacities))
    return Schedule(starts_out, mk, float(mk), status, feasible, prov)
