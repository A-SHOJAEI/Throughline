# Component: Progress Ingestion  (shared foundation for Phase 4 + real EVM)

## Purpose
The shared **progress** substrate both new tracks depend on. Reality capture (Phase 4) and the real
EVM/Earned-Schedule endpoint both consume "what's actually been built." Wire the **existing** canonical
entities (`ProgressObservation`, `ActualEvent` — built in Phase 0) through the engine + API so progress
enters from two sources — **manual actuals** and **capture-derived** — through one confidence-scored,
provenance-bearing model with a human review gate.

## Behavior / interface
- Reuse the Phase-0 entities: `ProgressObservation(status_ts, source_system, measured_qty, est_pct,
  confidence, review_state, location[], implicated_guid[], candidate_activity[], provenance_uri)` and
  `ActualEvent(actual_start, actual_finish, pct_complete, status_date, source)`.
- API: `POST /projects/{id}/progress` (a manual actual or an observation); `GET .../progress/timeline`;
  a **review queue** (`GET/POST .../progress/review`) — below-threshold-confidence observations land here
  and do **not** touch the schedule until approved; approval emits an `ActualEvent` + updates activity
  %-complete, with the transformation recorded (ADR 0001).
- Activity %-complete supports both a direct manual value and the capture-derived aggregation hook
  (`element_activity_map` → zone → activity, supplied by Phase 4).

## Locked decisions that apply
ADR 0001 (observations are evidence — never overwrite authoring/baseline; persist the transformation),
ADR 0007 (m:n element↔activity↔zone), ADR 0005 (no silent writes; HITL on low confidence), ADR 0008.

## Tests to write FIRST
- **contract:** every observation carries provenance + confidence; a below-threshold observation enters
  the review queue and does **not** update the schedule until approved; an approved observation yields a
  traceable `ActualEvent`; authoring entities are never overwritten (the transformation is recorded).
- **property (Hypothesis):** activity %C ∈ [0,1]; the per-activity actuals timeline does not regress
  without an explicit correction event; `review_state` transitions are valid.
- **golden:** manual actuals on a small project produce the expected EVM inputs (PV/EV/AC curve) that the
  EVM endpoint will consume.
- **api/auth:** endpoint schemas; who may submit vs approve (role-scoped).

## Public data for validation
Synthetic progress streams (the test-data factory); the committed schedule fixtures as the baseline to
apply progress against. No external data required.

## Definition of done
Progress enters via the API from manual + (Phase-4) capture sources through one model; HITL review on
low confidence enforced; provenance complete; coverage ≥ 90%. Unblocks both tracks below.
