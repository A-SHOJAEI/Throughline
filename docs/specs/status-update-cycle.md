# Component: Status-update cycle (Phase B1)

## Purpose
The weekly/monthly **update loop** a controls engineer runs: open a status period at a status date, enter
actuals (% complete, actual finish / actual duration) per activity or in bulk, let high-confidence updates
flow through `progress.ingest` → the re-forecast while low-confidence updates queue for human review (ADR
0005), then **close the period** — after which it is **immutable and audited** (ADR 0001/0006). Builds on
the existing progress primitives (`ingest`/`approve`/`reject`/`review_queue`/`timeline`) and the M5
`reforecast` engine; adds the **status-period lifecycle** that sequences a real update cycle.

## Scope / posture
The lifecycle lives in the in-memory `progress.ProgressStore` (alongside observations/actuals), mirroring
how progress works today — durable persistence of the whole progress subsystem (observations + actuals +
periods) is the existing documented follow-up (see `BLOCKERS.md`), not re-litigated here. The React/TS
update screen is grouped with the Phase B UI track; this component is the **API + engine** half whose gate
is "a controls engineer can run a weekly/monthly update."

## Behavior / interface (`progress.py`)
- **`StatusPeriod`** (dataclass): `id, project_id, status_date, state ∈ {"open","closed"}, sequence,
  opened_by, closed_by, closed_at`. `PeriodError` for illegal lifecycle transitions.
- **`open_period(store, *, project_id, status_date, by)` → StatusPeriod** — opens a new period. Refuses
  (`PeriodError`) if one is already open for the project, or if `status_date` does not strictly advance
  past the last closed period's status date (monotonic update cadence). `sequence` increments.
- **`current_period(store, project_id)`** — the open period, or None.
- **`enter_actuals(store, *, project_id, status_ts, rows, by, threshold=DEFAULT)` → list[Observation]** —
  bulk entry. Requires an OPEN period (else `PeriodError`). Each row =
  `{activity_code, pct, actual_duration_days?, confidence, provenance_uri, source_system}`; each is routed
  through `progress.ingest` (so high-confidence applies immediately + updates `activity_pct`;
  below-threshold → `pending_review`, untouched). The actual duration of a completed activity is carried on
  the observation (`measured_qty`) so the re-forecast can read it.
- **`close_period(store, period_id, *, by, at)` → StatusPeriod** — `open → closed`; sets `closed_by` /
  `closed_at`. Refuses (`PeriodError`) if already closed. After close, `enter_actuals` into that period is
  refused (immutable).
- **`period_history(store, project_id)` → list[StatusPeriod]** — all periods, by sequence (as-of history).
- **`reforecast_actuals(store, project)` → dict** — the `{source_code: {"pct", "actual"}}` map (from the
  ACCEPTED observations only) that feeds `reforecast.reforecast` — pending-review rows are excluded until
  approved. This is the `ingest → re-forecast` bridge; the re-forecast never touches the baseline (ADR 0001).

## Behavior / interface (`api.py`)
- `POST /projects/{id}/status-periods` `{status_date}` → opens (201), tenant-scoped, audits
  `status_period.open`.
- `POST /projects/{id}/status-periods/{pid}/actuals` `{rows:[...]}` → bulk enter (202), audits
  `actuals.enter` with the accepted/review counts; **409** if the period is closed or not open.
- `POST /status-periods/{pid}/close` → closes, audits `status_period.close`; **409** if already closed;
  tenant-scoped via the period's project.
- `GET /projects/{id}/status-periods` → the period history (tenant-scoped).
- `GET /projects/{id}/progress/review` (exists) surfaces the low-confidence queue for the period.

## Tests to write FIRST
- **update flows ingest → re-forecast:** open a period; `enter_actuals` with high-confidence completed
  activities that overran → they're `accepted` + `activity_pct` updated; `reforecast_actuals` reflects
  them; `reforecast.reforecast` over that map shows the expected slip (P50 later) — and the project's
  network hash is unchanged (baseline untouched, ADR 0001).
- **low-confidence routes to review:** a below-threshold row → `pending_review`, in `review_queue`, NOT in
  `reforecast_actuals`, `activity_pct` unchanged; after `approve`, it applies.
- **period close is immutable + auditable:** `close_period` flips state + records closer; a second close
  → `PeriodError`; `enter_actuals` after close → `PeriodError`; the API close emits a `status_period.close`
  audit row and a post-close actuals POST returns **409**.
- **one open period + monotonic cadence:** opening a second period while one is open → `PeriodError`;
  opening with a non-advancing `status_date` → `PeriodError`; `period_history` is complete and ordered.
- **API tenant-scoping:** open/actuals/close/history are tenant-scoped (cross-tenant → 403) and audited.

## Definition of done
The status-period lifecycle (open → bulk actuals → review queue → immutable audited close) works end to
end through the API; high-confidence updates flow to the re-forecast and low-confidence ones to review; a
closed period cannot be mutated; the re-forecast never touches the baseline; the existing suite stays
green; coverage ≥90% on the new `progress.py` lifecycle code (and api.py stays ≥90%). Durable persistence
of periods/observations is the shared progress-persistence follow-up (logged), not in this gate.
