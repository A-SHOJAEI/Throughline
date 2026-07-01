# Component: Time-Cost Trade-off + Multi-Objective Pareto  (Roadmap Phase 3, §5.2)

## Purpose
Turn single-objective optimization into **optioneering**: generate the Pareto frontier across the
objectives construction buyers actually trade (time, cost, peak resource, optionally cash flow), so a
PM can pick a point rather than accept one opaque "optimal" schedule.

## Behavior / interface
- **Time-cost trade-off (TCT):** activities carry modes with `(duration, cost)`; produce the set of
  Pareto-efficient `(makespan, total_cost)` points (classic Demeulemeester-Herroelen frontier).
- **Multi-objective:** `pareto(net, resources, objectives) -> [Option]` via **pymoo NSGA-II**
  (NSGA-III / MOEA/D for 3+ objectives) over the decision space (mode / crew / sequence choices); each
  candidate is evaluated by an RCPSP solve (or a fast serial-SGS proxy for large instances). Each
  `Option` reports `(time, cost, peak_resource, …)` plus the decisions that produced it.
- Reuses `solve_rcpsp`; feasibility delegated to the RCPSP layer.

## Locked decisions that apply
ADR 0003 (CP-SAT for evaluation; pymoo for the EA layer), ADR 0008 (TDD), ADR 0001 (options are
scenarios, not baselines).

## Tests to write FIRST
- **golden:** a small TCT problem with a hand-computed efficient frontier — assert the returned set
  equals the known Pareto-optimal points.
- **property (Hypothesis):** the returned set is **mutually non-dominated**; every option is feasible
  (passes precedence + resource checks via the RCPSP layer); the time-extreme option's makespan equals
  the unconstrained RCPSP optimum; dominated points are never returned.
- **contract:** deterministic given seed; provenance (the decisions behind each option).
- **benchmark:** Pareto generation within a bounded time for a moderate (e.g. ~200-activity) network.

## Public dataset for validation
PSPLIB-derived multi-mode instances and synthetic TCT problems; the deterministic RCPSP evaluator is
validated against PSPLIB in `rcpsp-cpsat.md`.

## Performance budget
Bounded-time frontier generation; the EA runs as an async job (never on the request thread).

## Definition of done
Known Pareto front recovered exactly on the golden; non-domination + feasibility properties hold;
provenance present; coverage ≥ 90%. Contributes to **M4**.
