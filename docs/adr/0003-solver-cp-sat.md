# ADR 0003: Solver of record — OR-Tools CP-SAT

Status: Accepted

## Context
Resource-constrained scheduling (RCPSP/MRCPSP) is NP-hard. Time-indexed MILP scales poorly
beyond ~100-200 activities. We need interactive what-if performance on real-sized networks.

## Decision
**OR-Tools CP-SAT** is the production solver: model activities as `IntervalVar`s,
`AddCumulative` for renewable resources, `AddNoOverlap` for unary resources, precedence as
`start_j >= end_i + lag`. Supporting tools: **Pyomo + HiGHS/SCIP** for transparent algebraic
models and offline PSPLIB benchmarking; **serial SGS + priority rules** for fast feasible
warm-starts and >5k-activity fallback; **pymoo (NSGA-II/III)** for multi-objective Pareto.
Metaheuristics (GA/SA/Tabu) are bounded-time improvers only, never guaranteed optimizers.

## Rationale
CP-SAT empirically beats time-indexed MILP beyond ~200 activities and ships RCPSP support.
Pyomo path preserves explainability/optimality proofs for benchmarking and special cases.

## Consequences
- Solver correctness is validated against PSPLIB (J30 to optimal; J60/J120 under a gap ceiling).
- Heavy solves run as async jobs, never on the request thread.

## Revisit trigger
If a single network routinely exceeds CP-SAT's interactive budget even with warm starts,
escalate the heuristic/metaheuristic fallback path.
