# B1 Exit Report — Status-update cycle (status-period lifecycle)

Phase B, component B1 (runbook §4). **A controls engineer can run a weekly/monthly update:** open a status
period at a status date → enter actuals in bulk (high-confidence flows through `progress.ingest` → the
re-forecast; low-confidence queues for human review, ADR 0005) → **close the period, after which it is
immutable + audited** (ADR 0001/0006). The re-forecast never touches the approved baseline. Strict TDD;
dual self-review (a verifier tasked with finding a way to mutate a closed period or slip un-reviewed
progress into the schedule).

## What changed
- **`progress.py` — the status-period lifecycle** on the in-memory `ProgressStore` (mirroring how
  observations/actuals already work; durable persistence is the shared progress-persistence follow-up):
  - `StatusPeriod` (id/project/status_date/state/sequence/opened_by/closed_by/closed_at) + `PeriodError`.
  - `open_period` — at most **one open period** per project + a **monotonic status-date cadence** (must
    advance past the last closed period).
  - `enter_actuals` — bulk; each row routes through `ingest` (high-confidence applies + updates
    `activity_pct`; below-threshold → `pending_review`), requires an OPEN period, and threads the operator
    as `applied_by="manual:<who>"` onto the recorded transformation. Completed-activity actual duration
    rides on the observation (`measured_qty`).
  - `close_period` — `open→closed`, records the closer; refuses a double-close.
  - `period_history`, `current_period`, `uses_periods`, and `reforecast_actuals` — the
    **ingest → re-forecast bridge** that builds the `{source_code:{pct,actual}}` map from the **applied**
    observations only (pending-review excluded until approved); read-only, never the baseline.
- **`api.py`** — `POST /projects/{id}/status-periods` (open, 201), `POST .../{pid}/actuals` (bulk, 202,
  409 if closed/not-open), `POST /status-periods/{pid}/close` (approver-gated, 409 double-close, tenant via
  the period's project), `GET .../status-periods` (history) — all tenant-scoped + audited
  (`status_period.open` / `actuals.enter` / `status_period.close`).
- **Closed periods seal the evidence store (review fix):** the legacy `POST /projects/{id}/progress`
  endpoint is now cadence-aware — once a project adopts periods, ingestion requires an open period, so a
  closed period genuinely seals against further progress (projects not using periods are unaffected).

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| Update flows `ingest` → re-forecast | high-confidence completed/overrun actuals → `accepted`, `activity_pct` updated, `reforecast_actuals` reflects them, `reforecast.reforecast` P50 pushes out (verifier reproduced on mixed batches) |
| Low-confidence routes to review | below-threshold row → `pending_review`, in `review_queue`, **absent** from `reforecast_actuals` + `activity_pct` until `approve` (then applied) |
| Period close is **immutable** | post-close `enter_actuals` → `PeriodError`/409; double-close → `PeriodError`/409; **legacy `/progress` sealed** after close (the bypass the verifier found, now fixed + tested) |
| One open period + monotonic cadence | second open while one is open → `PeriodError`; non-advancing status date → `PeriodError`; history complete + ordered |
| **Baseline untouched** (ADR 0001) | project network hash identical before/after the full open→actuals→close→reforecast cycle (verifier-probed) |
| Tenant-scoped + authz | open/actuals/close/history cross-tenant → 403 (incl. close-by-id resolving tenant via the period's project); close approver-gated (non-approver → 403); missing period → 404 |
| Operator provenance | the transformation records `manual:<operator>` (review NIT fixed) |
| Coverage | `progress.py` **96%**, `api.py` **91%** (≥90) |
| Full functional suite | **405 passed, 1 skipped, 15 deselected (benchmarks)**; ruff clean |

## Self-gating result
- **code-reviewer:** **PASS** (no BLOCKER/SHOULD-FIX) — domain safety (baseline untouched, no auto-apply of
  low-confidence, closed-period immutable, every action audited), lifecycle correctness, tenant scoping on
  every endpoint incl. period-id close, RED-first, disclosed `.get` fix judged a **strengthening** (it
  removed a vacuous `or rev` escape + a dead key). Two NITs.
- **verifier (falsification):** **GATE HOLDS** — could not mutate a closed period, slip un-reviewed
  progress into the map, defeat the monotonic cadence, or breach tenant scoping; confirmed baseline
  untouched and "latest observation wins" is correct. Reported one **out-of-scope real-world hole**
  (legacy `/progress` not period-aware).
- **Findings addressed (per the "fix what you find / best possible" standard):**
  - **Verifier's out-of-scope hole — FIXED (not just logged):** made the legacy `/progress` endpoint
    cadence-aware so a closed period seals the evidence store system-wide; added a regression test.
  - **Reviewer NIT (engine provenance) — FIXED:** operator threaded as `applied_by` onto the transformation.
  - **Reviewer NIT (defensive coverage) — addressed:** added cross-tenant-close (403) + missing-period
    (404) tests.
  - **Disclosed test fix:** review-queue assertion uses `.get` and drops the vacuous `or rev` — faithful
    strengthening, not a weakening (both subagents concurred).
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test) — **met.**

## Open / sequenced (logged, not blocking)
- **Durable persistence** of the whole progress subsystem (observations + actuals + **periods**) is the
  existing documented follow-up — the lifecycle currently lives in the in-memory `ProgressStore` like its
  siblings. Tracked in `BLOCKERS.md` (progress-persistence pass).
- The React/TS update screen is grouped with the **Phase B UI** track; this gate is the API + engine half.

**Gate: B1 (status-update cycle) — PASS.**
