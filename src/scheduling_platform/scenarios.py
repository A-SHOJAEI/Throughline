# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""B3 optioneering / what-if — the scenario surface over the gated RCPSP/Pareto engine (M4).

A what-if (`ScenarioSpec`: compress activities, add crew/shift capacity) is mapped to an
`OptioneeringInstance`; `pareto.pareto_frontier` returns the non-dominated time/cost/peak-resource options
(the engine guarantees feasibility + non-domination). Every option is tagged `artifact="scenario"`, and a
chosen option can be PROMOTED to a `forecast` artifact — never a baseline (ADR 0001: re-baselining is a
separate governed action, B4). The engine decides; this layer only builds the instance, tags, and gates.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from . import pareto


@dataclass(frozen=True)
class ScenarioSpec:
    objectives: tuple = ("time", "cost", "peak_resource")
    compress: float = 0.0          # max crash fraction per activity (0..0.8): the time-cost lever
    extra_capacity: int = 0        # renewable headroom from "add crew / work Saturdays"
    seed: int = 0
    base_capacity: int = 1         # one crew available before adding any (so crashing REQUIRES capacity)
    unit_cost: float = 1.0         # cost per activity-day at the normal mode


def build_instance(project, spec: ScenarioSpec) -> pareto.OptioneeringInstance:
    """Map the project + what-if levers to an OptioneeringInstance. Each activity gets a NORMAL mode
    (baseline duration, baseline cost, 1 crew) and — when `compress>0` — a CRASHED mode (shorter, costlier,
    more crew). Crashing is never cheaper (monotonic). Successors come from the relationships."""
    acts = list(project.activities)
    index = {a.id: i for i, a in enumerate(acts)}
    modes = []
    for a in acts:
        dur = int(a.duration_days or 0)
        normal = pareto.CostMode(duration=dur, cost=round(dur * spec.unit_cost, 4), demands=(1,))
        ms = [normal]
        if spec.compress > 0 and dur > 1:
            crashed_dur = max(1, round(dur * (1.0 - spec.compress)))
            if crashed_dur < dur:
                # cost scales inversely with duration (faster ⇒ dearer), and crashing needs more crew
                crashed_cost = round(normal.cost * dur / crashed_dur, 4)
                ms.append(pareto.CostMode(duration=crashed_dur, cost=crashed_cost, demands=(2,)))
        modes.append(tuple(ms))
    successors = []
    for a in acts:
        succ = tuple(sorted(index[r.successor.id] for r in project.relationships if r.predecessor.id == a.id))
        successors.append(succ)
    # Capacity must cover every activity's own crew demand, else that mode is individually infeasible
    # (RCPSP can serialize contention, but a single activity demanding > capacity is unschedulable).
    max_demand = max((m.demands[0] for ms in modes for m in ms if m.demands), default=1)
    capacity = max(spec.base_capacity + spec.extra_capacity, max_demand)
    return pareto.OptioneeringInstance(modes=tuple(modes), successors=tuple(successors),
                                       capacities=(capacity,))


# pareto's objective key for the peak-resource axis is "peak"; we expose the clearer "peak_resource".
_OBJECTIVE_ALIAS = {"time": "time", "cost": "cost", "peak_resource": "peak", "peak": "peak"}


def optioneer(project, spec: ScenarioSpec) -> dict:
    """Run the what-if: the non-dominated time/cost/peak-resource frontier, every option tagged
    `artifact="scenario"`. Feasibility + non-domination are guaranteed by `pareto.pareto_frontier`."""
    instance = build_instance(project, spec)
    engine_objectives = tuple(_OBJECTIVE_ALIAS.get(o, o) for o in spec.objectives)
    options = pareto.pareto_frontier(instance, objectives=engine_objectives, seed=spec.seed)
    capacity = instance.capacities[0] if instance.capacities else 0
    serialized = [
        {"artifact": "scenario", "time": o.time, "cost": o.cost, "peak_resource": o.peak_resource,
         "modes": list(o.modes), "provenance": o.provenance}
        for o in options
    ]
    return {
        "artifact": "scenario",
        "objectives": list(spec.objectives),
        "options": serialized,
        "provenance": {"engine": "scheduling_platform.scenarios", "capacity": capacity,
                       "compress": spec.compress, "extra_capacity": spec.extra_capacity, "seed": spec.seed},
    }


def promote_to_forecast(scenario_result: dict, option_index: int, *, project_id) -> dict:
    """Promote a chosen scenario option to a FORECAST artifact (origin = scenario). There is no path here
    to a baseline — re-baselining is a separate, governed, multi-approval action (ADR 0001, B4)."""
    options = scenario_result["options"]
    if not isinstance(option_index, int) or not 0 <= option_index < len(options):
        # reject out-of-range / negative explicitly (negative would silently wrap to a valid option)
        raise IndexError(f"no option at index {option_index} (0..{len(options) - 1})")
    option = options[option_index]
    return {
        "artifact": "forecast",
        "origin": "scenario",
        "project_id": str(project_id),
        "status": "draft",
        "option": option,
        "provenance": {"engine": "scheduling_platform.scenarios", "promoted_from": "scenario",
                       "objectives": scenario_result.get("objectives", [])},
    }


def scenario_executor(store):
    """Job executor for kind=="scenario": load the project from the store, run the optioneering frontier,
    return the tagged result (mirrors executors.import_executor)."""

    def _execute(kind, payload):
        if kind != "scenario":
            raise ValueError(f"scenario_executor handles only 'scenario' jobs, not {kind!r}")
        project = store.projects.get(uuid.UUID(str(payload["project_id"])))
        if project is None:
            raise ValueError(f"unknown project: {payload.get('project_id')}")
        spec = ScenarioSpec(
            objectives=tuple(payload.get("objectives") or ("time", "cost")),
            compress=float(payload.get("compress", 0.0)),
            extra_capacity=int(payload.get("extra_capacity", 0)),
            seed=int(payload.get("seed", 0)),
        )
        result = optioneer(project, spec)
        result["project_id"] = str(project.id)
        return result

    return _execute
