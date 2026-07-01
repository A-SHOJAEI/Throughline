# Component: RCPSP / MRCPSP + Resource Leveling (CP-SAT)  (Roadmap Phase 3, §5.2)

## Purpose
Move from logic-feasible to **resource-feasible** scheduling: given the network plus renewable
resource capacities, assign start times that respect precedence AND resource limits, minimizing
makespan (the RCPSP). Plus multi-mode (MRCPSP) and resource leveling. This is the optimization core
that powers what-if and optioneering.

## Behavior / interface
- `solve_rcpsp(net, resources, *, objective="makespan", time_limit_s=...) -> Schedule` using
  **OR-Tools CP-SAT** (ADR 0003): an `IntervalVar(start, size=dur, end)` per activity;
  `AddCumulative(intervals, demands, capacity)` per renewable resource; precedence as
  `start_j >= end_i + lag`; minimize the makespan var. Return start times + the objective value.
- **MRCPSP:** optional `IntervalVar` per mode + `AddExactlyOne(mode_literals)`; non-renewable
  resource budgets as global sums; per-mode durations/demands.
- **Resource leveling:** min-moment heuristic + a CP-SAT post-pass that smooths the resource
  histogram within a makespan bound (no capacity violation).
- CP-SAT works in **integer working-time** (offset space, consistent with the kernel's materialized
  index). The returned solution must be re-expanded to calendar dates via `cpm` and validated.

## Locked decisions that apply
ADR 0003 (CP-SAT is the solver of record; Pyomo/HiGHS reserved for offline benchmarking), ADR 0002
(integer offset space), ADR 0008 (TDD), ADR 0001 (solutions are scenario artifacts, never the baseline).

## Tests to write FIRST
- **PSPLIB regression (headline correctness proof):** load PSPLIB `.sm` instances; **J30 must solve
  to the known optimal makespan** (PSPLIB publishes optima); **J60/J120 within a fixed mean
  optimality-gap ceiling vs best-known**, and the gap **may not regress** between commits (record a
  gap table in CI). This is the trust anchor for the solver.
- **golden:** a small hand-verifiable RCPSP (e.g. the classic Pritsker instance) with a known optimal.
- **property (Hypothesis):** the returned schedule violates **no** precedence and **no** resource
  capacity at any time step; makespan ≥ the critical-path length (resources can only delay); feasible
  for any generated valid instance.
- **contract:** deterministic given seed/params + time limit; never mutates a baseline.
- **benchmark:** first feasible **< 5 s @ 1k activities**; near-optimal **< 60 s @ 1k** (roadmap NFRs).
- **leveling:** the resource histogram's peak/moment drops vs unleveled within the makespan bound,
  with zero capacity violations.

## Public dataset for validation
**PSPLIB** J30/J60/J120 — http://www.om-db.wi.tum.de/psplib/main.html (loader: https://pypi.org/project/psplib/);
best-known solutions also at UGent OR&S — https://www.projectmanagement.ugent.be/research/project_scheduling/rcpsp.
Download into `tests/fixtures/psplib/` (git-ignored like the other large fixtures; commit a tiny J30
subset for deterministic CI).

## Performance budget
First feasible < 5 s @ 1k; near-optimal < 60 s @ 1k; leveling post-pass bounded.

## Definition of done
J30 solved to optimal; J60/J120 under the gap ceiling with a committed CI gap table; leveling reduces
the resource moment with no violations; perf budgets held; coverage ≥ 90%. Contributes to **M4**.
