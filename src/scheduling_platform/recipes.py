# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Generative scheduling recipes (Roadmap Phase 3, §5.3; docs/specs/generative-recipes.md).

A *recipe* is a typed, parameterised template that expands an element set into a concrete activity
network: per element, an ordered chain of tasks (durations scaling with quantity / crew / shift),
linked across elements by a chosen zone order, with renewable crew demands. ``enumerate_scenarios``
materialises the parameter grid; ``instantiate`` builds a canonical Project (DCMA-checkable) plus the
RCPSP demands/capacities; ``validate`` enforces a valid DAG + the DCMA-14 structural checks; ``solve``
runs ``rcpsp.solve_rcpsp`` (optionally warm-started from a neighbour); ``generate`` ties the whole
optioneering loop together and returns the non-dominated set over the requested objectives.

Generated networks are *scenario* artifacts — never the authoritative baseline (ADR 0001). Every
activity carries provenance back to (recipe, task, element, parameters) so "where did this come
from?" is answerable in one lookup.
"""
from __future__ import annotations

import datetime as dt
import itertools
import uuid
from collections import deque
from dataclasses import dataclass, field

from . import dcma, models as M, rcpsp

# A continuous calendar (every weekday worked) so durations are plain day counts; a Monday data date.
_CONTINUOUS = [True] * 7
_EPOCH = dt.date(2026, 6, 1)

# The structure-determined subset of the DCMA-14 suite (the others depend on dates / actuals /
# resourcing the recipe does not author). A generated network must pass all of these.
_STRUCTURAL_CHECKS = (
    "logic", "leads", "lags", "relationship_types", "hard_constraints",
    "high_duration", "critical_path_test",
)


# --------------------------------------------------------------------------- DSL


@dataclass(frozen=True)
class Element:
    """A unit of scope the recipe expands over (a zone/area), with a work quantity."""
    name: str
    quantity: float


@dataclass(frozen=True)
class TaskTemplate:
    """One step applied per element. duration = base_duration + round(quantity * work_per_unit /
    (crew * productivity * shift)); a fixed step sets work_per_unit=0 and a positive base_duration."""
    name: str
    base_duration: int
    work_per_unit: float
    resource: str


@dataclass(frozen=True)
class Recipe:
    name: str
    tasks: tuple            # tuple[TaskTemplate], chained FS within each element
    parameters: dict        # {param_name: tuple of allowed values}; "crew" + "zone_order" are honored
    productivity: float = 1.0


class Scenario:
    """One point in the parameter grid (a concrete choice for every recipe parameter)."""

    def __init__(self, params):
        self.params = dict(params)

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Scenario({self.params!r})"


@dataclass(frozen=True)
class Network:
    """An instantiated scenario: a canonical (DCMA-checkable) Project plus the RCPSP resource model
    and full provenance. A scenario artifact, never a baseline (ADR 0001)."""
    project: object
    demands: dict           # {activity_id: per-resource demand tuple}
    capacities: tuple       # [num_resources]
    resources: tuple        # resource names, index-aligned with demands/capacities
    provenance: dict
    activity_provenance: dict   # {activity_id: {recipe, task, element, parameters}}


@dataclass(frozen=True)
class ValidationReport:
    ok: bool
    dag: bool
    dcma_failures: tuple = ()


@dataclass(frozen=True)
class Option:
    """A scored scenario on (or off) the Pareto frontier."""
    scenario: Scenario
    time: int
    cost: float
    peak_resource: int
    provenance: dict = field(default_factory=dict)


# --------------------------------------------------------------------------- enumeration


def enumerate_scenarios(recipe: Recipe) -> list:
    """The Cartesian product of the recipe's parameter values — count == product of cardinalities."""
    keys = list(recipe.parameters)
    grids = [recipe.parameters[k] for k in keys]
    return [Scenario(dict(zip(keys, combo))) for combo in itertools.product(*grids)]


# --------------------------------------------------------------------------- instantiation


def _duration(task: TaskTemplate, quantity: float, crew: int, productivity: float, shift: int) -> int:
    work = quantity * task.work_per_unit / (crew * productivity * shift)
    return int(task.base_duration + round(work))


def instantiate(recipe: Recipe, elements, scenario: Scenario) -> Network:
    """Expand the recipe over the elements under one scenario into a canonical Network."""
    params = scenario.params
    crew = int(params["crew"])
    zone_order = tuple(params["zone_order"])
    shift = int(params.get("shift", 1))
    by_name = {e.name: e for e in elements}

    resources = tuple(sorted({t.resource for t in recipe.tasks}))
    res_index = {r: i for i, r in enumerate(resources)}
    capacities = tuple(crew for _ in resources)  # one crew per resource family

    project = M.Project(id=uuid.uuid4(), name=f"{recipe.name}:scenario",
                        data_date=_EPOCH, status="scenario")
    cal = M.Calendar(id=uuid.uuid4(), project=project, name="cal",
                     workweek_mask=list(_CONTINUOUS), exceptions=[])

    demands: dict = {}
    activity_provenance: dict = {}
    last_of_prev_element = None  # the final activity of the previously placed element (zone order)

    for zone in zone_order:
        element = by_name[zone]
        prev_task_activity = None
        first_activity = None
        for task in recipe.tasks:
            dur = _duration(task, element.quantity, crew, recipe.productivity, shift)
            act = M.Activity(id=uuid.uuid4(), project=project,
                             source_code=f"{task.name}-{zone}", name=f"{task.name}-{zone}",
                             duration_days=dur, calendar=cal)
            demand = tuple(crew if r == task.resource else 0 for r in resources)
            demands[act.id] = demand
            activity_provenance[act.id] = {
                "recipe": recipe.name, "task": task.name, "element": zone, "parameters": dict(params),
            }
            if prev_task_activity is not None:           # chain tasks within the element
                _link(project, prev_task_activity, act, cal)
            if first_activity is None:
                first_activity = act
            prev_task_activity = act
        if last_of_prev_element is not None:             # zone ordering: prev element -> this element
            _link(project, last_of_prev_element, first_activity, cal)
        last_of_prev_element = prev_task_activity

    provenance = {
        "engine": "scheduling_platform.recipes",
        "recipe": recipe.name,
        "parameters": dict(params),
        "artifact": "scenario",           # ADR 0001 — never the authoritative baseline
        "resources": resources,
    }
    _ = res_index  # demands already index-aligned to `resources`
    return Network(project=project, demands=demands, capacities=capacities, resources=resources,
                   provenance=provenance, activity_provenance=activity_provenance)


def _link(project, predecessor, successor, calendar) -> None:
    M.Relationship(id=uuid.uuid4(), project=project, predecessor=predecessor, successor=successor,
                   type=M.RelationshipType.FS, lag_days=0, calendar=calendar)


# --------------------------------------------------------------------------- validation


def _is_dag(project) -> bool:
    succ: dict = {a.id: [] for a in project.activities}
    indeg: dict = {a.id: 0 for a in project.activities}
    for r in project.relationships:
        succ[r.predecessor.id].append(r.successor.id)
        indeg[r.successor.id] += 1
    queue = deque(i for i, d in indeg.items() if d == 0)
    seen = 0
    while queue:
        node = queue.popleft()
        seen += 1
        for nxt in succ[node]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)
    return seen == len(indeg)


def validate(network: Network) -> ValidationReport:
    """A generated network is valid iff it is a DAG and passes the DCMA-14 structural checks."""
    if not _is_dag(network.project):
        return ValidationReport(ok=False, dag=False, dcma_failures=("cycle",))
    report = dcma.assess(network.project)
    failures = tuple(k for k in _STRUCTURAL_CHECKS if not report.checks[k].passed)
    return ValidationReport(ok=(not failures), dag=True, dcma_failures=failures)


# --------------------------------------------------------------------------- solve / score


def _to_instance(network: Network):
    acts = list(network.project.activities)
    index = {a.id: i for i, a in enumerate(acts)}
    durations = tuple(a.duration_days for a in acts)
    succ_lists: list = [[] for _ in acts]
    for r in network.project.relationships:
        succ_lists[index[r.predecessor.id]].append(index[r.successor.id])
    successors = tuple(tuple(sorted(s)) for s in succ_lists)
    demands = tuple(network.demands[a.id] for a in acts)
    return rcpsp.RcpspInstance(durations=durations, successors=successors,
                               demands=demands, capacities=network.capacities), acts


def solve(network: Network, *, warm_start=None, time_limit_s: float = 10.0, seed: int = 0):
    """Resource-feasible schedule for the network; optionally warm-started from a prior Schedule
    (a CP-SAT hint — it speeds search without changing the optimum)."""
    instance, _ = _to_instance(network)
    hint = warm_start.starts if (warm_start is not None and warm_start.starts) else None
    return rcpsp.solve_rcpsp(instance, time_limit_s=time_limit_s, seed=seed, hint=hint)


def _peak_usage(instance: rcpsp.RcpspInstance, schedule) -> int:
    if not schedule.feasible or schedule.makespan <= 0:
        return 0
    peak = 0
    for r in range(instance.num_resources):
        for t in range(schedule.makespan):
            usage = sum(instance.demands[j][r]
                        for j in range(instance.num_jobs)
                        if schedule.starts[j] <= t < schedule.starts[j] + instance.durations[j])
            peak = max(peak, usage)
    return peak


def score(network: Network, schedule) -> tuple:
    """(time, cost, peak_resource) for a solved network. cost = total crew-days (sum of duration *
    demand); peak_resource = the maximum concurrent renewable usage."""
    instance, _ = _to_instance(network)
    cost = float(sum(instance.durations[j] * sum(instance.demands[j])
                     for j in range(instance.num_jobs)))
    return schedule.makespan, cost, _peak_usage(instance, schedule)


# --------------------------------------------------------------------------- optioneering


def _objective_vector(option: Option, objectives) -> tuple:
    attr = {"time": option.time, "cost": option.cost, "peak": option.peak_resource}
    return tuple(attr[o] for o in objectives)


def _dominates(a: tuple, b: tuple) -> bool:
    return all(x <= y for x, y in zip(a, b)) and any(x < y for x, y in zip(a, b))


def generate(recipe: Recipe, elements, *, objectives=("time", "cost"), seed: int = 0,
             time_limit_s: float = 10.0) -> list:
    """Enumerate the scenario grid, instantiate + validate + (warm-started) solve each, score it on
    the requested objectives, and return the non-dominated set of Options (the Pareto frontier)."""
    options: list = []
    previous = None
    for scenario in enumerate_scenarios(recipe):
        network = instantiate(recipe, elements, scenario)
        if not validate(network).ok:
            continue
        schedule = solve(network, warm_start=previous, time_limit_s=time_limit_s, seed=seed)
        if not schedule.feasible:
            continue
        previous = schedule
        t, cost, peak = score(network, schedule)
        options.append(Option(
            scenario=scenario, time=t, cost=cost, peak_resource=peak,
            provenance={"engine": "scheduling_platform.recipes", "recipe": recipe.name,
                        "parameters": dict(scenario.params), "objectives": tuple(objectives),
                        "artifact": "scenario"},
        ))

    vectors = [(_objective_vector(o, objectives), o) for o in options]
    frontier = [o for v, o in vectors if not any(_dominates(w, v) for w, _ in vectors if w != v)]
    return sorted(frontier, key=lambda o: _objective_vector(o, objectives))
