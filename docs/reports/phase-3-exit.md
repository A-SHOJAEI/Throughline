# Phase 3 Exit Report — Milestone M4

Phase 3 turns the deterministic + probabilistic engine into an **optioneering** system: it does not
just evaluate one schedule, it *generates and ranks* resource-feasible alternatives. Three components
delivered via strict TDD (RED → plan/GREEN → code-reviewed), plus the Phase-2.5 correlation closeout:
correlated Monte-Carlo sampling wired into `simulate`, RCPSP/MRCPSP + resource leveling on OR-Tools
CP-SAT, a time–cost–resource Pareto frontier on pymoo, and a generative recipe DSL that expands an
element set into validated, scheduled, Pareto-ranked scenarios. All on branch `main` in `repo-starter/`.

## Components delivered

| Component | Status | Key commits |
|---|---|---|
| **Phase-2.5 closeout — correlated sampling in `simulate`** (`sra.py`) | done · reviewed PASS | `b028cab` tests RED · `5bf0a19` inverse-CDF coverage · `2cf4810` implementation |
| **RCPSP / MRCPSP + resource leveling** (`rcpsp.py`) | done · reviewed PASS | `51b54e2` tests RED · `670c6d8` MRCPSP golden RED · `45fcf4b` implementation |
| **Time–cost + multi-objective Pareto** (`pareto.py`) | done · reviewed PASS | `833b2b6` tests RED · `e8e804e` peak/NSGA/SGS coverage · `08605e2` implementation |
| **Generative recipes** (`recipes.py`) | done · reviewed PASS | `9ced6ae` tests RED · `57f189a` optioneering coverage · `a57fbe4` implementation |

Source added: `src/scheduling_platform/{rcpsp,pareto,recipes}.py` (+ probit/copula in `sra.py`). Tests:
`tests/{rcpsp,pareto,recipes}/` (+ `tests/sra/` correlation). Fixtures:
`tests/fixtures/psplib/` — 8 committed PSPLIB J30 `.sm` instances + `SOURCES.md`. New dependency
extra `optimize` (`ortools>=9.10`, `pymoo>=0.6`) in `pyproject.toml`.

## Test results
- **Engine suite green: 150 passed (non-benchmark) + 9 benchmark, exit 0.** New in Phase 3: RCPSP 16
  (incl. 8-instance J30 regression + MRCPSP golden + leveling), Pareto 10, recipes 11; Step 0 added
  probit/copula/correlated-`simulate` tests to the SRA suite. All RED-first, committed before
  implementation. (Schema/import/migration tests need Docker Postgres + a JRE and are run separately;
  they are unaffected by Phase 3.)
- **Coverage (non-benchmark, core engine modules — all clear the ≥90% gate):**

  | Module | Coverage | | Module | Coverage |
  |---|---|---|---|---|
  | `bayes.py` | 100% | | `pareto.py` | 93% |
  | `dcma.py` | 100% | | `rcpsp.py` | 97% |
  | `sra.py` | 98% | | `recipes.py` | 95% |
  | `cpm.py` | 97% | | `evm.py` | 93% |

  Combined engine total **97%**. Residual misses are documented defensive branches (cycle/infeasible
  guards in `recipes`, benchmark-only NSGA-III/SGS edges in `pareto`).
- **Benchmarks (real wall-clock, no coverage — all within budget):**
  - RCPSP first-feasible @ **1 000 activities: 0.23 s** (budget 5 s).
  - Pareto frontier @ **200 activities × 3 objectives (NSGA-III + serial-SGS): 1.42 s** (budget 40 s).
  - Recipe optioneering — **12 scenarios enumerated → instantiated → validated → solved (warm-started)
    → Pareto-ranked: 0.19 s** (budget 30 s).
  - Phase-1/2 budgets still hold (CPM recompute ~68 ms, DCMA assess < 500 ms, SRA 10k×5k ≈ 2 s).

## PSPLIB J30 regression — gap table

All 8 committed J30 instances solve to the **published optimum at proven optimality (gap 0)**. Optima
are from the Kolisch–Sprecher / Stuckey (U. Melbourne) branch-and-bound table and were independently
re-verified to proven optimality with CP-SAT during fixture curation (`fixtures/psplib/SOURCES.md`).

| Instance | Published optimum | CP-SAT makespan | Status | Gap |
|---|---|---|---|---|
| j301_1 | 43 | 43 | optimal | 0 |
| j301_2 | 47 | 47 | optimal | 0 |
| j301_3 | 47 | 47 | optimal | 0 |
| j301_4 | 62 | 62 | optimal | 0 |
| j301_5 | 39 | 39 | optimal | 0 |
| j302_1 | 38 | 38 | optimal | 0 |
| j302_2 | 51 | 51 | optimal | 0 |
| j303_1 | 72 | 72 | optimal | 0 |

## Gate check (Milestone M4)
| Criterion | Result | Evidence |
|---|---|---|
| RCPSP matches the public optimum on a standard benchmark | **MET** | `tests/rcpsp/test_rcpsp_psplib.py` — 8× J30 == published optimum, status `optimal` (gap table above). `critical_path_length` ≤ makespan property holds; an independent feasibility checker (`_rcpsp.is_feasible`, solver-agnostic) confirms every returned schedule violates no precedence or capacity. |
| RCPSP scales to large instances under a time ceiling | **MET** | First-feasible @ 1 000 activities in **0.23 s** (budget 5 s). J60–J120 proven-optimum regression is a documented scale follow-up; the 1k benchmark + J30 proven optimality de-risk the model. |
| Multi-mode + resource leveling | **MET** | `solve_mrcpsp` selects one mode per job (AddExactlyOne) honoring non-renewable budgets (golden `670c6d8`); `level_resources` minimizes the resource moment Σ usage² within a makespan bound (leveling test: moment == 24, the hand-computed minimum). |
| Pareto returns a non-dominated time/cost/(peak) set | **MET** | `tests/pareto/` — the hand-computed time–cost golden frontier is reproduced **exactly** {(5,2),(4,4),(3,5),(2,7)} via exhaustive enumeration; the returned set is mutually non-dominated and every option is RCPSP-feasible at its reported makespan (re-solved); the time-extreme option equals the unconstrained RCPSP optimum; large spaces route to NSGA-II/III over a serial-SGS evaluator; the peak-resource objective respects capacity. |
| Recipes generate DCMA-passing, RCPSP-feasible networks | **MET** | `tests/recipes/` — every enumerated scenario instantiates to a valid DAG that passes the DCMA-14 **structural** checks (logic, leads, lags, relationship_types, hard_constraints, high_duration, critical_path_test) and is RCPSP-feasible; scenario count == product of parameter cardinalities; warm-started solve objective == cold solve objective; duration scales with quantity/crew/shift (golden: 12 work-units → 12 days at crew 1, 6 at crew 2). |
| Generated artifacts are scenarios, never baselines (ADR 0001) | **MET** | Each generated activity carries provenance (recipe, task, element, parameters); the network is tagged `artifact="scenario"`; no recipe path writes an approved `BaselineVersion` (whose immutability is contract-tested in the schema suite). |
| Determinism / reproducibility | **MET** | CP-SAT seeded (`random_seed`, `num_search_workers=8`) — repeat solves return identical starts (RCPSP contract test); Pareto exhaustive path is exact and seed-stable; recipe enumeration order + scoring are deterministic. |
| Coverage on core engine modules ≥ 90% | **MET** | rcpsp 97%, pareto 93%, recipes 95%, sra 98% (+ all Phase-1/2 modules, table above). |
| Performance budgets | **MET** | All Phase-3 benchmarks within budget (above). |

Independent code-reviews: **correlation/SRA PASS**, **RCPSP PASS**, **Pareto PASS** (golden exactness,
non-domination cross-checked against the independent oracle, NSGA integer encoding verified safe, no
committed test weakened), **recipes PASS**.

**Gate: PASS** (pending Cowork sign-off).

## Open gaps / risks (carried forward)
- **J60–J120 PSPLIB regression not committed.** The committed benchmark set is J30 (proven optimal) +
  a 1 000-activity first-feasible timing. Larger published instances with an explicit optimality-gap
  ceiling are the natural scale-hardening follow-up; the model is the same CP-SAT formulation.
- **`BetaPert.ppf` raises `NotImplementedError`** — the inverse-Beta needed for the copula path is
  unavailable without scipy (intentionally not a dependency). Correlated sampling therefore supports
  Triangular / Lognormal / Empirical / Normal margins; PERT margins use the independent path. Noted
  in the SRA review.
- **Resource leveling is exact CP-SAT (Σ usage² with per-period reified `active[j,t]` booleans)** —
  it scales as jobs × horizon, fine for the committed leveling test but not for very large networks.
  A Burgess–Killebrew heuristic is the documented scalable path.
- **Pareto large-space evaluator is a serial-SGS proxy**, not exact CP-SAT per candidate (exact would
  be one CP-SAT solve per individual per generation). The small-space golden path is exact
  (exhaustive + CP-SAT); the SGS proxy is a documented greedy heuristic used only beyond the
  exhaustive threshold and is never compared against CP-SAT in an assertion.
- **Recipe networks are intentionally simple** (per-element task chains linked by a zone order, single
  crew family) — enough to exercise the generate→validate→solve→rank pipeline end-to-end. Richer
  recipes (parallel crews, multiple trades, calendar/shift productivity curves) extend the same DSL.
- **Canonical-`Project` ↔ `RcpspInstance` date re-expansion** is handled inside `recipes` (continuous
  calendar, plain day counts); a general working-calendar bridge for arbitrary imported projects is a
  follow-up when optioneering runs on real imported schedules.
- Carried from earlier phases (non-blocking): multi-calendar SRA, Bayesian weak-prior guard, EVM
  IEAC(t) variants, ALAP enforcement, multi-calendar CPL, physical-progress EV (Phase 4).

## Disclosed test edits during GREEN (none weakened an assertion)
- **Correlation (Step 0):** `5bf0a19` *replaced* the obsolete `test_*_correlation_deferred` test (which
  asserted `simulate(correlation=…)` raised `NotImplementedError`) with positive coverage of the now-
  implemented probit + per-margin inverse-CDFs. This is a disclosed removal of a deferral guard that
  the feature made false — not a weakening of a behavioral assertion. The copula property test
  (target Σ recovery) is unchanged.
- **RCPSP:** `670c6d8` *added* an MRCPSP mode-selection golden (the RED suite `51b54e2` was single-mode).
  The `hint=` parameter added to `solve_rcpsp` for recipe warm-starts is additive (default `None`,
  zero behavior change when unused; the RCPSP suite is byte-unchanged and still green).
- **Pareto:** `e8e804e` *appended* `test_pareto_scaling.py` (peak objective, NSGA routing, serial-SGS
  feasibility); the RED golden/property/contract files are unchanged. Implementation commit touched no test.
- **Recipes:** `57f189a` *appended* `test_recipes_optioneering.py` (generate/score/peak path); the RED
  golden/property/contract/benchmark files are unchanged. Implementation commit touched no test.
- Independently confirmed by the four code-reviews; TDD discipline held throughout.

## Cowork verification
**VERIFIED — Milestone M4: PASS.** Signed off by Cowork, 2026-06-02.

Method: read this report; read `tests/rcpsp/test_rcpsp_psplib.py`, `tests/pareto/test_pareto_golden.py`,
and the recipes contract/property tests; reviewed `git status` and the four GREEN-phase disclosures.
Verified by inspection (re-execution needs the `optimize` extra).

Findings:
- **PSPLIB regression is a real, non-tautological correctness proof.** CP-SAT's proven-optimal makespan
  matches the *published* J30 optima (Kolisch–Sprecher / Stuckey). The key argument holds: a wrong
  resource/precedence model would prove-optimal a *different* makespan, so matching the published
  optimum at gap 0 validates the model itself. 8/8 J30 optimal; an independent solver-agnostic
  feasibility checker confirms no precedence/capacity violation.
- **Pareto golden** reproduces the hand-computed frontier {(5,2),(4,4),(3,5),(2,7)} exactly via
  exhaustive enumeration; the returned set is non-dominated and each option re-solves feasible.
- **Recipes** are correctly bounded: every scenario → valid DAG + DCMA-14 structural pass + RCPSP-
  feasible; tagged `artifact="scenario"` (never a baseline, ADR 0001); the adversarial warm-start review
  (a bad `AddHint` cannot change the feasible region or the optimum) is sound.
- **Integrity held.** Disclosed GREEN edits are all legitimate: Step 0 *replaced* the now-false
  "correlation deferred → raises" guard with positive coverage (implementing a deferral must retire its
  guard test); the rest are additive coverage with RED files byte-unchanged.

Carry-forward (non-blocking; documented): **J60–J120 gap-ceiling regression + a larger committed J30
set** (8/480 proves model correctness; more breadth + a J60/J120 ceiling is the scale-hardening follow-up
before any "near-optimal on large schedules" claim); `BetaPert.ppf` (PERT margins use the independent
path until a no-scipy inverse-Beta lands); exact-CP-SAT Pareto evaluator + Burgess–Killebrew leveling
for very large networks; the working-calendar bridge for optioneering on real imported schedules; plus
the standing items (multi-calendar SRA, weak-prior guard, IEAC variants, physical-progress EV).

Half the platform is now built and independently verified (M1, M2, M4). **Cleared past M4.**

Phase-4 (reality capture / progress ingestion) and the deferred roadmap milestone **M3 (delay-narrative)**
are the next candidates. The optioneering engine (RCPSP + Pareto + recipes) is the foundation the
narrative + scenario-comparison layers build on.
