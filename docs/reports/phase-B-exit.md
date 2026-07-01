# Phase B Exit Report — Practitioner workflow (make it genuinely useful)

Runbook §4. Phase B turns the gated engine into the workflow a controls engineer / PM actually runs: a
status-update cycle, the report/export package, optioneering, and the governed baseline lifecycle — each
**backend dual-subagent-gated** and surfaced in **TDD'd React/TS screens** against the typed client. Every
component held the line on the domain invariants (ADR 0001 baseline immutability, ADR 0005 human-in-the-loop,
ADR 0006 audit, ADR 0007 by-value evidence). No fabricated numbers, no weakened gates.

## Components (each: spec → RED → GREEN → code-reviewer + falsification-verifier → exit report)
| Component | Exit report | Result |
|---|---|---|
| **B2 — schedule export** (XER + P6-XML, round-trip-isomorphic) | `schedule-export-exit.md` | **PASS** (both subagents falsified a real XER date/duration-loss bug first → fixed) |
| **B2 — report suite** (DCMA/EVM-ES/SRA/look-ahead/narrative → PDF+DOCX+XLSX) | `report-suite-exit.md` | **PASS** (reconcile-to-engine + parse-back; 98% cov) |
| **B1 — status-update cycle** (open→actuals→review→immutable close) | `status-update-cycle-exit.md` | **PASS** (verifier found + fixed a legacy-`/progress` close-bypass) |
| **B3 — optioneering / what-if** (scenario frontier → promote to forecast, never baseline) | `optioneering-exit.md` | **PASS** (non-dominated + feasible; never-a-baseline contract) |
| **B4 — baselines / revisions / period history** (governed N-distinct-approval, immutable, as-of) | `baseline-lifecycle-exit.md` | **PASS** (hardened: engine distinctness + server-enforced floor of 2) |
| **Phase B UI** (status-update, optioneering, baseline-lifecycle screens) | this report | **PASS** (dual-gate; 58 UI tests, tsc clean, build green) |

## What Phase B delivers (the gate: a real update cycle + reports + what-if + governed baselines)
- **Update cycle:** open a status period at a status date → enter actuals in bulk (high-confidence flows
  through `progress.ingest` → the re-forecast; low-confidence → the review queue) → close the period
  (immutable + audited; a closed period seals even the legacy ingestion path).
- **Report package:** the DCMA-14 / EVM-ES+S-curve / SRA-tornado / 1·3·6-week look-ahead / delay-narrative
  reports render to **PDF + DOCX (+ XLSX)** as files, every printed figure reconciling to the engine that
  produced it; schedules export to **XER + P6-XML** round-trip-isomorphic.
- **Optioneering:** a what-if runs as a job over the RCPSP/Pareto engine → the non-dominated
  time/cost/peak-resource frontier (every option feasible + tagged `scenario`) → promote one to a
  **forecast** (never a baseline, ADR 0001).
- **Governed baselines:** multiple baselines; re-baselining needs **N distinct approvals** (engine-validated,
  server-floored at 2); an approved baseline is immutable; history is queryable **as-of** a date.

## Acceptance (real, measured)
| Gate | Result |
|---|---|
| Backend functional suite | **417 passed, 1 skipped, 15 deselected (benchmarks)**; ruff clean |
| Core-module coverage | importer 94%, reports 98%, progress 96%, scenarios 97%, api 91–95% (all ≥90) |
| UI suite | **58 passed** (Vitest+RTL+MSW/fakeClient); `tsc --noEmit` clean; `vite build` succeeds |
| Typed client | regenerated from the live OpenAPI (FE types derive from BE truth) — B1/B3/B4 endpoints present |
| Domain invariants | baseline immutability, HITL review, audit, never-a-baseline-from-scenario — all verifier-probed |

## Self-gating
Every component met the rule: **(dual-subagent PASS) ∧ (every threshold met) ∧ (no weakened test vs git
history).** The dual gate caught a real defect or hardening gap in **every** component — all **fixed, not
deferred** (per the "fix what you find / best possible" standard): XER date/duration loss (B2-export);
DCMA boolean-reconciliation + matplotlib-extra (B2-reports); legacy-`/progress` close-bypass (B1);
negative-promote-index (B3); approval-distinctness + governed floor (B4); unmount guard + surfaced write
errors (UI). All disclosed test edits were strengthenings, never weakenings.

## Open / sequenced (logged in `BLOCKERS.md`, not gate-blocking)
- **Durable persistence** of the progress subsystem (observations + actuals + status periods),
  scenarios/forecasts, and the as-of baseline history is one coherent follow-up for the pre-E
  production-hardening pass (the in-memory stores mirror the established pattern; the SqlAlchemy
  `BaselineVersion`/`ProgressObservation` tables + the immutability ORM event already exist).
- **Report-package download endpoint + screen:** the B2 report engine produces files server-side
  (`build_monthly_package`); a thin HTTP download surface + a ReportPackage screen is the remaining bit to
  surface it in the UI (the export endpoint already serves XER/P6-XML).
- Phase-6 carry-forwards remain (A4b tenant backfill→fail-closed, A4c WBS-branch RBAC, real OIDC).

**Phase B gate — PASS.** The practitioner workflow is usable end-to-end against the gated engine. Next per
the runbook: **Phase G** (reality-capture CV model training), then F → V → D → E.
