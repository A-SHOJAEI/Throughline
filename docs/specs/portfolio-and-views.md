# Component: Portfolio Rollup + LBMS Flowline + Baseline-vs-Current Compare  (controls/UI deepening)

## Purpose
The executive/owner and scheduler views the engine can already support: a **portfolio rollup** (milestone
confidence, delay exposure, productivity drift across projects), the **LBMS flowline** (location-based)
view, and a **baseline-vs-current compare**.

## Behavior / interface
- **Portfolio:** a warehouse-style projection over **immutable project snapshots** (never live solver
  queries) — milestone confidence (from SRA P-bands), delay exposure by project/package/trade, productivity
  drift. `GET /portfolio`.
- **Flowline (LBMS):** location/zone on the Y axis, time on X, a production-rate flowline per activity/
  trade (ties to the zones + location aggregation from Phase 4). `GET /projects/{id}/flowline`.
- **Compare:** baseline-vs-current diff. (Note: the CPM `diff()` was a *suggested* API deferred in Phase 1
  as untested — **spec + build it now**, test-first.) → a change list (added/removed/shifted activities,
  logic, dates) + a visual diff. `GET /projects/{id}/compare?baseline=…`.

## Locked decisions that apply
ADR 0001 (portfolio over immutable snapshots; compare reads the baseline, never mutates it), ADR 0002
(analytical projection, not the solver store), ADR 0008.

## Tests to write FIRST
- **portfolio:** the rollup **reconciles** to per-project truth (sum/aggregate correctness over snapshot
  fixtures); no live-solver dependency; milestone-confidence maps to the SRA P-bands.
- **flowline:** a flowline's slope == the production rate; the zone↔time mapping is correct.
- **compare:** the diff lists **exactly** the changed activities/logic/dates vs the baseline; the baseline
  is untouched (contract).
- **UI:** each view binds the API shapes through the typed client; dense states handled.

## Public data for validation
Synthetic multi-project snapshots (test-data factory); the committed schedule fixture for compare.

## Design briefs
The three new screens (portfolio dashboard, flowline, compare) get Claude Design briefs in
`docs/design/briefs/` (Cowork authors them at the start of the UI integration sub-step).

## Definition of done
Portfolio reconciles to per-project truth; flowline math correct; compare lists real diffs with the
baseline untouched; screens bound to the API; coverage ≥ 90%.
