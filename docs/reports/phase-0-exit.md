# Phase 0 Exit Report

Foundation phase: the canonical data model/schema (Component 1) and lossless schedule
import/export via MPXJ (Component 2). Drafted by Claude Code for Cowork verification against the
Phase-0 gate (M1 precursor). All work is on branch `main` in `repo-starter/`.

## Components delivered

| Component | Status | Key commits |
|---|---|---|
| Phase-0 bootstrap (env, deps, fixtures, ADR/spec sync) | done | `2fa3313` scaffolding · `4ccb04c` gitignore vendored fixtures · `2845d25` JPype1+org.mpxj+phase-1 specs · `e39daa0` committed deterministic fixtures · `7a6c615` testcontainers dev dep |
| **Canonical data model & schema** (SQLAlchemy 2.0 + Alembic) | done | `7b11007` tests RED · `c62a6ad` test-harness corrections · `f668439` implementation |
| **Schema extension for import** (planned dates, relationship↔project link; migrations 0002/0003) | done | `fd10ae1` |
| **Schedule import/export via MPXJ** (`org.mpxj`) | done | `dd5944d` tests RED · `a164f26` fixture-oracle corrections · `c1b7bac` implementation |

Source layout: `src/scheduling_platform/{db,errors,baseline,network,importer}.py` + `models/`
(authoring / observation / mapping + enums); `migrations/` (Alembic env + `0001`→`0002`→`0003`);
`tests/schema/` and `tests/import/`.

## Test results
- **Unit / golden / property / contract:** **31 passed, 0 failed, 0 skipped** (full suite, incl.
  slow). Schema 17 (golden, Hypothesis property, 6 contract/audit, 2 migration, 2 benchmark);
  Import 14 (golden, calendar fidelity, round-trip ×4 fixtures, well-formedness ×4, 2 edge,
  Hypothesis property, 10k benchmark). All RED-first, committed before implementation.
- **Benchmarks (latency vs budget — all within budget):**
  - Schema bulk insert 10k activities + ~20k relationships: ~4.4–5.1 s (test budget 8 s; the
    spec's "10k activities < 5 s" measured ~1.4 s in isolation).
  - Schema adjacency load @ 10k: < 200 ms (spec budget).
  - Import a 10k-activity schedule: < 30 s excl. cold JVM (spec budget).
  - (Wall-clock asserts are gated off under coverage instrumentation; enforced in `pytest -m benchmark`.)
- **Calibration:** N/A for Phase 0 (introduced in Phase 2 — Brier/CRPS on the NYC dataset).
- **Coverage (core modules, `--cov=scheduling_platform`, non-slow run):** **98% total** —
  `network.py` 100%, `models/*` 98–100%, `importer.py` **97%**, `db`/`errors`/`baseline`/`enums` 100%.
  Both core modules (schema, import) exceed the ≥90% gate.

## Gate check (Milestone M1 precursor — playbook §5)
| Criterion | Result | Evidence |
|---|---|---|
| Lossless import of all (committed) public samples | **MET** | `tests/import/test_import_roundtrip.py` — parse → canonical → export PMXML → re-parse is lossless on source codes, relationship type + lag, calendar working-week, leaf planned dates, WBS structure, and the network version hash, for XER / MPP / MSPDI / MPX. Golden assertions on the 55-task XER pass. |
| Schema migrations reversible | **MET** | `tests/schema/test_migration.py` — `upgrade head` → `downgrade base` (×2) clean across `0001`→`0002`→`0003`, and `compare_metadata == []` (no autogenerate drift) against the ORM models. |
| Baseline snapshot immutable (contract test) | **MET** | `tests/schema/test_contract.py::test_approved_baseline_cannot_be_mutated` — a `before_update` guard raises `BaselineImmutableError` on any update to an approved `BaselineVersion`. Provenance NOT-NULL, one-query provenance, authoring/observation separation, and DAG-enforced inserts also pass. |

**Gate: PASS** (pending Cowork sign-off).

## Open gaps / risks (carried forward)
- **WBS round-trip is structural, not exact-code.** PMXML re-derives WBS code strings (and prefixes
  them) on export, so the round-trip asserts WBS *structure* (node count, depth, per-activity
  depth); exact WBS codes are asserted in the golden test on the *original* import. Summary tasks
  use their NAME as `source_code` (PMXML rewrites a summary's own activity-id into its WBS path).
- **Summary-task dates are derived rollups** (MPXJ recomputes them from children), so the date
  round-trip compares only leaf activities' authored planned dates.
- **Edge cases deferred:** hard-constraint and out-of-sequence-progress round-trip are not yet
  asserted (relationship types FS/SS/FF/SF, negative lag, and multiple calendars ARE covered).
- **Lag** is normalized to integer working days; sub-day lags would round.
- **IFC import not implemented** — a committed `.ifc` fixture exists; the IFC path is Phase 4 (ADR 0004).
- **Manual XER fixtures not added:** PlanAcademy (email/form-gated) and NAVFAC (paid ~$97) were
  not downloaded; the committed subset + the git-ignored MPXJ clone cover all formats.
- **Test infrastructure prerequisites:** schema tests need **Docker** (ephemeral Postgres via
  testcontainers, ADR 0002); import tests need a **JRE (JDK 17 verified)**, JVM started with
  `-Xrs` to coexist with pytest's faulthandler. `JPype1` is pinned in `pyproject.toml` (mpxj does
  not declare it); MPXJ uses the **`org.mpxj`** namespace (not `net.sf.mpxj`).
- **Test edits during GREEN (disclosed, none weakening an assertion):** `c62a6ad` (schema harness
  defects: masked DB password, fixture isolation, coverage-gated benchmark timing) — independently
  validated by the code-reviewer; `a164f26` (import fixture-oracle: working-day exceptions, summary
  rollups). `pyproject.toml` was modified to extend extras; the schema gained additive columns
  (planned dates, relationship project link) under the approved "extend schema" decision.
- **Coverage tail:** `importer.py` 97% — uncovered lines are fallback branches (duration-unit
  fallback, unsupported-format guard, no-WBS path).

## Cowork verification
**VERIFIED — Phase-0 gate (M1 precursor): PASS.** Signed off by Cowork, 2026-05-31.

Method: read this report; inspected the full diffs of the disclosed test-edit commits
(`c62a6ad`, `a164f26`); confirmed the baseline-immutability guard, the three reversible Alembic
migrations (a real `downgrade()` in each), the genuine `org.mpxj` importer (no stubs /
`NotImplementedError`), and the round-trip assertion set (source codes, relation type+lag,
calendar masks, leaf planned dates, WBS structure, network hash). Not re-executed (the audit
environment lacks Docker/JDK); verified by inspection.

Findings:
- **The test edits did NOT weaken any contract.** `c62a6ad`: the `str(engine.url)` →
  `render_as_string(hide_password=False)` fix corrected a password-masking bug that would have
  blocked *any* correct implementation; function-scoping `_schema` fixes a container-DB collision
  with the migration tests. `a164f26`: both edits corrected objectively-wrong fixture oracles (the
  "6 days a week" calendar's 5 exceptions are working-day overrides, not holidays; summary-task
  dates are derived rollups, so the date round-trip rightly compares only authored leaf dates).
  All disclosed and isolated as `test(...)` commits — the discipline held.
- The three gate criteria are met with real evidence; the WBS-structural / summary-rollup scoping
  decisions are sound.

Carry-forward (none blocks the gate; folded into Phase 1 — see `phase-1-prompts.md`):
1. **Enforce benchmarks in CI.** Timing asserts are coverage-gated, so they only run under
   `pytest -m benchmark` (no coverage). Add a dedicated no-coverage benchmark CI job so perf
   budgets actually fail on regression (numbers were measured manually this round).
2. **Assert the spec's literal budget.** Add an activities-only timed block asserting "10k
   activities < 5 s" (≈1.4 s measured) alongside the 8 s combined block.
3. **Hard constraints.** CPM's backward pass and DCMA check #5 depend on them — confirm constraint
   import and add handling + a round-trip assertion early in Phase 1 (closes a deferred gap).
4. **Lock calendar-exception polarity.** Re-add an assertion that the "6 days a week" exceptions are
   working-day overrides (`working is True`), so a polarity regression is caught.

Phase-1 specs and prompt pack are already written (`docs/specs/cpm-kernel.md`,
`dcma14-validator.md`, `phase-1-prompts.md`). **Cleared to start Phase 1.**
