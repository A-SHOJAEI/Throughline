# Phase 1 Exit Report — Milestone M1

Engine phase: the deterministic, calendar-aware **CPM kernel** (Component §7.1) and the
**DCMA-14 + GAO schedule-health validator** (Component §7.2), preceded by the four Phase-0
carry-forward fixes. Drafted by Claude Code for Cowork verification against the **M1** gate. All
work is on branch `main` in `repo-starter/`, strict TDD throughout (tests committed RED first).

## Components delivered

| Component | Status | Key commits |
|---|---|---|
| **Step A — Phase-0 carry-forward** (all 4 sign-off items) | done | `9fd6fc8` ci: benchmark job w/o coverage · `f1ceb67` test: literal "10k < 5 s" insert budget · `6837457` test(RED) + `ea2e9e9` feat: hard-constraint import/export round-trip · `05adbb3` test: calendar-exception polarity guard |
| **Calendar-aware CPM kernel** (`cpm.py`) | done | `5c0b8e0` tests RED · `5691262` implementation |
| **DCMA-14 + GAO validator** (`dcma.py`) | done | `95d218d` tests RED · `598de06` test-harness corrections (disclosed) · `11c4c6e` implementation |

Source added: `src/scheduling_platform/cpm.py` (forward/backward passes, total/free float, critical +
dual-critical paths, near-critical, working-time operator, `CpmResult`) and
`src/scheduling_platform/dcma.py` (`assess()` → `HealthReport`/`CheckResult`, the 14 checks, pinned
`THRESHOLDS`, GAO rollup). Tests: `tests/cpm/` and `tests/dcma/` (each with golden / property /
contract / benchmark + a CPM parity test against the committed P6 XER).

## Test results
- **Full suite: 73 passed, 0 failed, 0 skipped** (`-m "not benchmark"` → 66, plus `-m benchmark` → 7).
  - **Schema + Import (incl. Step-A additions): 33** — all Phase-0 tests plus the literal 10k<5 s
    insert budget, the hard-constraint round-trip, and the calendar-exception polarity guard.
  - **CPM: 18** — golden (FS/SS/FF/SF, ±lag, holiday+weekend shift, dual-critical), Hypothesis
    invariants (EF=ES+dur, TF≥0, forward/backward agree, cycle rejection, FS↔SS symmetry), contract
    (determinism / no-baseline-mutation / provenance), **P6 parity** (XER), and 2 benchmarks.
  - **DCMA: 22** — contract (the 14 thresholds pinned + per-check provenance + GAO rollup +
    determinism + baseline-immutability), golden
    (clean passes all 14 with hand-scored values; a defect-injected schedule trips each fail
    condition; imposed deadline → negative float + low CPLI), property (bounded metrics, clean
    always passes, 11 single-defect isolation cases), and 1 benchmark.
- **Benchmarks (real wall-clock, no coverage — all within budget):**
  - CPM recompute @ 10k: **~68 ms** (spec budget < 200 ms).
  - CPM near-critical scan @ 10k: **~86 ms** (spec budget < 100 ms).
  - DCMA full 14-point assessment @ 10k: **< 500 ms** (spec budget).
  - Schema bulk insert / adjacency load and import-10k budgets from Phase 0 still pass.
  - (Timing asserts are gated off under coverage instrumentation and enforced by the `benchmark`
    CI job — Step-A item 1.)
- **Coverage (`--cov=scheduling_platform`, non-benchmark run): 96% total.** Core modules:
  **`cpm.py` 97%**, **`dcma.py` 100%**, `models/authoring.py` 95%, `importer.py` 94% — all clear the
  ≥90% gate. Uncovered CPM lines are defensive branches (no-mask fallback, all-non-working guard,
  unreachable relationship-type `else`).

## Gate check (Milestone M1)
| Criterion | Result | Evidence |
|---|---|---|
| CPM matches a reference scheduling tool within working-day tolerance | **MET** | `tests/cpm/test_cpm_parity.py` — ≥90% of leaf-activity start dates match the imported P6 XER within ±1 working day. Hand-worked golden oracles (incl. dual-critical and calendar shift) pass exactly. |
| CPM is deterministic and never mutates a baseline | **MET** | `tests/cpm/test_cpm_contract.py` — identical input → identical output incl. wall-clock-free provenance; `compute()` leaves an approved `BaselineVersion.snapshot` untouched (ADR 0001). |
| CPM performance budget (< 200 ms recompute @ 10k) | **MET** | `tests/cpm/test_cpm_benchmark.py` — ~68 ms recompute, ~86 ms near-critical (network materialized once into integer-indexed arrays per ADR 0002). |
| DCMA-14 thresholds fixed and pinned against drift | **MET** | `tests/dcma/test_dcma_contract.py::test_thresholds_are_the_canonical_dcma_values` pins all 14 canonical thresholds; a silent change fails the test (ADR 0006). |
| Every DCMA check matches hand-scored references on clean + defective schedules | **MET** | `tests/dcma/test_dcma_golden.py` (clean passes all 14; defect-injected schedule trips logic/leads/lags/relationship-types/hard-constraints/high-duration; deadline → negative-float + CPLI) and the 11 single-defect isolation cases in `test_dcma_property.py`. |
| GAO best-practices summary produced; DCMA budget (< 500 ms @ 10k) | **MET** | `HealthReport.gao` rollup (comprehensive / well-constructed / credible / controlled); `tests/dcma/test_dcma_benchmark.py` within budget. |
| Coverage on core engine modules ≥ 90% | **MET** | cpm 97%, dcma 100%. |

**Gate: PASS** (pending Cowork sign-off).

## Open gaps / risks (carried forward to Phase 2)
- **Hard-constraint *enforcement* in the CPM pass is deferred** (no CPM test covers it; the
  committed fixtures schedule ASAP). Import preserves `constraint_type`/`constraint_date`
  (`ea2e9e9`) and DCMA check #5 *counts* hard constraints, but the forward/backward pass does not
  yet pin dates to MSO/MFO/SNLT/FNLT. Closes via a future spec + golden case.
- **CPM `diff(baseline, current)`** is in the spec's *suggested* API but has no test, so it is not
  implemented (TDD: never ship untested behavior). Add when a baseline-vs-current diff is specced.
- **DCMA actuals / resources / baseline are parameters, not model reads.** The in-memory canonical
  `Project` does not expose `ActualEvent` / `ResourceAssignment` collections, so checks 9/10/11/13
  take `status_date` / `actual_finishes` / `resourced` from the caller. The persistence layer must
  supply them; a future ORM relationship (or a service-layer join) would let `assess()` read them
  directly.
- **CPLI / negative-float offset is computed in calendar days** (`deadline − project_finish`). Exact
  for the continuous-calendar test schedules; for multi-calendar projects the project-float offset
  should be counted in working days. Refine alongside hard-constraint enforcement.
- **CPM parity is asserted only on the P6 XER** (the substantive construction schedule), not the
  tiny MS-Project committed fixtures. The reviewer judged this acceptable; a small follow-up parity
  test or a spec note narrowing "all fixtures" to the P6 XER is recommended (non-blocking).
- **Parity tolerance** is calendar-day ±1 at a 90% fraction — a reasonable operationalization of
  "working-day tolerance," slightly looser than a strict per-activity working-day check.

## Disclosed test edits during GREEN (none weakened an assertion)
- **CPM:** none — no `tests/cpm/` file was modified between the RED commit and GREEN
  (`git diff 5c0b8e0..5691262 -- tests/cpm/` is empty; the implementation commit touched only
  `cpm.py`). Independently confirmed by the code-reviewer (Step 3, verdict **PASS**, 97% coverage).
- **DCMA:** `598de06` corrected two test-harness defects, both disclosed and neither weakening an
  assertion: (1) a builder discarded the activity returned by `add_activity`, raising `KeyError`
  before the high-float assertion ran; (2) a Hypothesis bound asserted offender counts ≤ *activity*
  count for relationship-based checks, whose offenders are bounded by the *relationship* count
  (a generated schedule can have more relationships than activities). The validator was correct;
  the wrong-oracle was surfaced by Hypothesis and fixed.

## Cowork verification
**VERIFIED — Milestone M1: PASS.** Signed off by Cowork, 2026-05-31.

Method: inspected `git diff 5c0b8e0..5691262 -- tests/cpm/` (empty — CPM passed its original RED
tests with no test edits); reviewed the full `598de06` DCMA diff; confirmed the threshold pin test
asserts the canonical 14 values (+ `HIGH_FLOAT_DAYS`/`HIGH_DURATION_DAYS == 44`), the parity test,
and that `cpm.py` has no stubs. Verified by inspection (audit env lacks Docker/JDK to re-execute).

Findings:
- **Integrity holds.** CPM: no test changed RED→GREEN. DCMA `598de06`: two disclosed
  scaffolding/oracle fixes — a builder that dropped a node reference (KeyError before an assertion)
  and a Hypothesis bound that wrongly capped relationship-offenders by activity count (the corrected
  relationship-count bound is right). No correctness assertion weakened.
- **M1 met with real evidence:** exact golden oracles for the CPM arithmetic; ≥90% of leaf starts
  within ±1 day of the real P6 XER; deterministic + baseline untouched; ~68 ms/~86 ms @10k; DCMA
  thresholds pinned three ways; clean + 11 single-defect isolation cases; cpm 97% / dcma 100%; 73 green.

**Condition (does not block M1, but GATES Phase 2): hard-constraint enforcement.** `cpm.py` has no
constraint logic, so the pass ignores MSO/MFO/SNET/FNLT/SNLT/FNET — the root cause of both the
looser P6 parity tolerance (~10% residual ≈ the constrained/leveled activities) and the calendar-day
CPLI offset. Acceptable for M1 (committed fixtures schedule ASAP), but **Monte Carlo runs the CPM
pass thousands of times — on any schedule with binding constraints, every simulated date would be
wrong.** Promoted to **Phase 1.5, a mandatory closeout before the Monte Carlo engine** — spec
`docs/specs/cpm-constraints.md`, sequenced as **Step A** of `docs/specs/phase-2-prompts.md`. The
working-day CPLI/float-offset refinement rides along with it.

Other deferrals (CPM `diff()` untested→unbuilt; DCMA actuals/resources as caller params; parity on
the P6 XER only) are acceptable and scheduled. Phase-2 specs are written. **Cleared: Phase 1.5 → Phase 2.**
