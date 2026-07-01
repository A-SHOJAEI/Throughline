# Phase 3 — Claude Code prompt pack (optimization & generative scheduling)

**Prerequisite:** Milestone **M2 verified — PASS**. Same discipline: tests first, committed RED and
separately; never weaken a test; plan mode for multi-file work; `code-reviewer` before done. Phase 3
turns the deterministic + probabilistic engine into **optioneering** — resource-feasible schedules,
trade-off frontiers, and recipe-generated options. Gate = **Milestone M4**.

### Step 0 — (Recommended) Phase-2.5 closeout: wire correlation into `simulate` — OPTIONAL, not a gate
> Independent of Phase 3, but close it before Phase 4. Read the M2 carry-forward in
> `docs/reports/phase-2-exit.md`. Add a no-dependency inverse-normal CDF (probit via the Acklam /
> Beasley-Springer-Moro rational approximation; unit-test it against known z-quantiles), then wire the
> tested `gaussian_copula` into `simulate(correlation=…)` so durations can be correlated. Keep the
> independent path as the default. Tests first (RED): correlated runs reproduce a target Σ in the
> output finish distribution and widen P80/P90 vs independent. Commit `feat(sra): correlated duration sampling via copula`.

### Step 1 — RCPSP (CP-SAT) tests, RED
> Read `/docs/specs/rcpsp-cpsat.md` and ADR 0003/0002/0008. Download a small **PSPLIB** J30 subset into `tests/fixtures/psplib/` (+ `SOURCES.md`). Write ONLY the tests in `/tests/rcpsp/` — the PSPLIB regression (J30 → known optimal makespan; a J60/J120 mean-gap ceiling that may not regress), a hand-verifiable golden RCPSP, property (no precedence/resource violation at any time step; makespan ≥ critical-path length), contract (determinism, no baseline mutation), and the first-feasible `<5 s @1k` benchmark. Do NOT implement. Confirm RED, commit `test(rcpsp): add failing tests per spec`.

### Step 2 — RCPSP + resource leveling, GREEN
> Enter plan mode; propose the OR-Tools CP-SAT model (IntervalVar + AddCumulative + precedence in integer offset space, re-expanded to calendar dates via `cpm`), MRCPSP (optional intervals per mode + AddExactlyOne), and min-moment resource leveling + CP-SAT post-pass. Implement in `/src/` until green within budget; record the PSPLIB gap table. Don't modify tests. Commit `feat(rcpsp): CP-SAT RCPSP/MRCPSP + resource leveling`. Run `code-reviewer`.

### Step 3 — Multi-objective Pareto tests, RED
> Read `/docs/specs/multiobjective-pareto.md`. Write ONLY the tests in `/tests/pareto/` — golden (a small time-cost problem with a hand-computed efficient frontier), property (returned set mutually non-dominated; every option feasible via the RCPSP layer; time-extreme == unconstrained RCPSP optimum), contract (determinism + provenance), and a bounded-time benchmark. Confirm RED, commit `test(pareto): add failing tests per spec`.

### Step 4 — Time-cost + Pareto, GREEN
> Enter plan mode; implement TCT + multi-objective Pareto via **pymoo NSGA-II** (NSGA-III for 3+ objectives), evaluating candidates through `solve_rcpsp` (serial-SGS proxy for large instances). Implement until green. Don't modify tests. Commit `feat(pareto): time-cost + NSGA-II Pareto optioneering`. Run `code-reviewer`.

### Step 5 — Generative recipes tests, RED
> Read `/docs/specs/generative-recipes.md`. Write ONLY the tests in `/tests/recipes/` — golden (a recipe over a known element set → expected activities/logic/resources; duration scales with quantity/crew), property (every generated network is a valid DAG, passes DCMA-14 structural checks, is RCPSP-feasible; scenario count == product of parameter cardinalities; warm-start objective == cold), contract (provenance recipe→activity; generated schedules can never be a baseline). Confirm RED, commit `test(recipes): add failing tests per spec`.

### Step 6 — Recipe DSL + scenario enumeration, GREEN
> Enter plan mode; implement the typed recipe DSL, `enumerate_scenarios`, `instantiate`, the validate→solve→score pipeline (DCMA + structural gate before solving; warm-started RCPSP; Pareto ranking). Implement until green. Don't modify tests. Commit `feat(recipes): generative scheduling recipe DSL + optioneering`. Run `code-reviewer`.

### Step 7 — Phase-3 gate (Milestone M4)
> Run the full suite + benchmarks. Draft `/docs/reports/phase-3-exit.md` (playbook template): components + commit hashes, test results, coverage, and the **M4 gate** — the committed PSPLIB gap table (J30 optimal; J60/J120 under ceiling); recipes produce DCMA-passing, RCPSP-feasible schedules; the Pareto explorer returns non-dominated time/cost/peak-resource options. List open gaps.

### Then — back to Cowork
Paste the exit report into Cowork to verify **M4**. Next decision there: **Phase 4** (reality-capture
mapping + closed-loop reforecasting, validated on public Scan-to-BIM datasets + synthetic progress) or
pull the deferred **M3 delay-narrative generator** forward (high-value, no reality capture needed).

---
**Notes**
- PSPLIB is the solver's correctness anchor — treat the J30-optimal + J60/J120-gap regression as the
  headline M4 evidence (commit the gap table so regressions are visible).
- Generated schedules and solver outputs are **scenario artifacts** — never written to the authoritative
  baseline (ADR 0001); the LLM may draft recipes but the deterministic validator/solver decides
  feasibility (ADR 0005).
- Heavy solves and the EA run as async jobs, never on the request thread.
