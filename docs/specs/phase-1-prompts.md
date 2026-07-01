# Phase 1 — Claude Code prompt pack (CPM kernel + DCMA-14)

**Prerequisite:** Phase 0 complete and **Cowork-verified — gate PASS (2026-05-31)**. The Step-A
fixes (JPype1, fixtures) and the schema + import build are already done and committed. Do Step A
(carry-forwards) first, then Step 1.

### Step A — Carry-forward fixes from the Phase-0 verification (do these first)
> Items from the Cowork sign-off that don't block the gate but should be closed before the CPM
> kernel builds on them. Keep TDD discipline — extend/correct tests with disclosure; never weaken
> an assertion. Commit each as its own `test(...)` / `ci(...)` commit.
> 1. **Benchmark CI job:** add a CI step that runs `pytest -m benchmark` WITHOUT coverage, so the
>    wall-clock budgets actually fail on regression (they're skipped while the coverage tracer is active).
> 2. **Literal insert budget:** in `tests/schema/test_benchmark.py`, add an activities-only timed
>    block asserting the spec's "10k activities < 5 s" (~1.4 s measured), alongside the existing
>    8 s combined activities+relationships block.
> 3. **Hard-constraint import:** confirm `constraint_type` / `constraint_date` import from the
>    fixtures and add a round-trip assertion for them in `tests/import/`. CPM's backward pass and
>    DCMA check #5 both depend on hard constraints, so close this before Step 1.
> 4. **Calendar-exception polarity:** in `tests/import/test_import_golden.py`, re-add an assertion
>    that the "6 days a week" calendar's exceptions are working-day overrides (`working is True`),
>    so a polarity regression is caught.

### Step 1 — CPM tests, RED
> Read `/docs/specs/cpm-kernel.md` and ADRs 0001/0002/0006/0008. Write ONLY the tests for the CPM kernel in `/tests/cpm/` — golden (hand-worked networks for each relationship type × calendar, including a published textbook AON example, positive/negative lag, a calendar with a holiday + weekend that shifts dependents, and a dual-critical-path network), property-based (Hypothesis invariants from the spec), contract (no baseline mutation; determinism), and the parity test against the committed public fixtures. Add the `<200 ms @ 10k` benchmark (mark `benchmark`). Do NOT implement. Confirm the tests fail for the right reasons, then commit: `test(cpm): add failing tests per spec`.

### Step 2 — CPM implementation, GREEN
> Enter plan mode (Shift+Tab) and propose the calendar-aware CPM kernel — a custom arithmetic kernel with a "next working instant" operator composing project/resource/activity calendars; NetworkX only as a topological-order / longest-path helper — to satisfy `/tests/cpm/` and `/docs/specs/cpm-kernel.md`. After I approve, implement in `/src/`. Do NOT modify the tests. Iterate until `pytest` is green and the benchmark holds. Commit: `feat(cpm): implement calendar-aware CPM kernel`.

### Step 3 — Review the kernel
> Use the `code-reviewer` subagent: confirm coverage ≥ 90% on the kernel, no committed test was weakened, and the parity test passes on every committed fixture. Report the checklist.

### Step 4 — DCMA-14 tests, RED
> Read `/docs/specs/dcma14-validator.md`. Write ONLY the validator tests in `/tests/dcma/` — golden (a clean schedule plus defect-injected schedules that each trip one of the 14 checks), property (percentages bounded; a clean synthetic schedule passes all 14; adding one defect flips exactly its check), and contract (the 14 thresholds are pinned to the canonical values; report carries provenance). Use the test-data factory's defect injector. Confirm RED, then commit: `test(dcma): add failing tests per spec`.

### Step 5 — DCMA-14 implementation, GREEN
> Enter plan mode and propose the 14-check validator + GAO best-practices summary built on top of the CPM kernel, using the fixed thresholds from the spec. After approval, implement in `/src/` until green. Do NOT modify the tests or the thresholds. Commit: `feat(dcma): implement DCMA-14 + GAO health validator`.

### Step 6 — Phase-1 gate (Milestone M1)
> Run the full suite + benchmarks. Draft `/docs/reports/phase-1-exit.md` using the Phase Exit / QA Report template: components delivered (with commit hashes), test results, coverage, and the **M1 gate** — CPM date parity with P6/MSP on the committed fixtures (working-day tolerance), the DCMA report matching the hand-scored reference, and all property tests green. List any open gaps.

### Then — back to Cowork
Paste the exit report into Cowork to verify **Milestone M1** and get the Phase 2 specs: Monte
Carlo SRA, correlated/risk-driver durations, Bayesian NIG update, EVM + Earned Schedule, and
explainable driver attribution — the wedge's core value, calibrated on the NYC public dataset.

---
**Notes**
- Same discipline as Phase 0: tests first, committed separately; never weaken a test or change a
  DCMA threshold to make code pass; plan mode for multi-file work.
- The `PostToolUse` hook runs `pytest` after each edit for fast in-loop feedback.
