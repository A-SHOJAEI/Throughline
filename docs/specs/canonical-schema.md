# Component: Canonical Data Model & Schema  (Roadmap Phase 0)

## Purpose
The relational system of record for the whole platform: the schedule network, baselines,
forecasts, and the observation/evidence side — modeled so that authoring artifacts and
observations never collide, baselines are immutable, and every value is traceable. This is
the foundation every later component builds on, so its invariants must be airtight.

## Behavior / interface
SQLAlchemy 2.0 models + an initial Alembic migration. UUID primary keys everywhere; external
source identifiers preserved alongside.

**Authoring / control entities**
- `Project` (uuid, name, data_date, status)
- `WBSNode` (uuid, project, parent, code, name) — tree
- `Activity` (uuid, project, **source_code** [original task_id/code], name, duration_days,
  calendar, wbs, type, constraint_type?, constraint_date?)
- `Relationship` (uuid, predecessor→Activity, successor→Activity, **type ∈ {FS,SS,FF,SF}**,
  **lag_days integer**, calendar) — FIRST-CLASS, not an attribute of activity
- `Calendar` (uuid, name, workweek mask, exceptions[]), `Resource`, `ResourceAssignment`,
  `CostAccount` (code_system ∈ {MasterFormat,UniFormat,OmniClass}, code)
- `BaselineVersion` (uuid, project, created_at, **immutable snapshot payload**, approvals[])
- `ForecastVersion`, `Scenario`

**Observation / evidence entities (append-only, confidence-scored)**
- `ActualEvent` (activity, status_date, actual_start?, actual_finish?, pct_complete, source)
- `ProgressObservation` (uuid, status_ts, source_system, measured_qty?, est_pct, **confidence**,
  review_state, location[], implicated_guid[], candidate_activity[], **provenance_uri** NOT NULL)
- `ModelElement` (ifc_guid, ifc_class, geometry_ptr), `LocationZone` (project→building→level→area)
- `RiskDriver`, `Issue` (BCF), `DocumentReference`

**The mapping (ADR 0007)**
- `element_activity_map(uuid, bim_guid, activity_id, cost_code, zone_id, weight numeric,
  confidence numeric, effective_date, created_by)` — many-to-many, first-class.

## Locked decisions that apply
ADR 0001 (baseline immutability + authoring/observation separation), ADR 0002 (PostgreSQL
system of record), ADR 0007 (m:n progress identity), ADR 0008 (TDD).

## Tests to write FIRST
- **golden:** build a small fixed project (5 activities, mixed FS/SS relationships, one
  calendar with a holiday); persist and reload via the ORM; assert each relationship's
  `type` + `lag_days` + `calendar` survive, and that `source_code` and UUID are both preserved.
- **property (Hypothesis):** for randomly generated valid networks —
  (a) a cycle can never be committed (DAG enforced at write or via a validated insert path);
  (b) `Relationship.type` only accepts {FS,SS,FF,SF}; (c) `lag_days` is integer;
  (d) re-serializing a `BaselineVersion` snapshot yields a byte-stable, equal payload.
- **contract/audit:**
  (a) any attempt to mutate an *approved* `BaselineVersion` is rejected (raises / blocked);
  (b) `ProgressObservation.provenance_uri` and `confidence` are NOT NULL;
  (c) "where did this number come from?" resolves in ONE query (observation → provenance_uri
  + source_system); (d) the observation write-path cannot update an authoring entity in place.
- **migration:** `alembic upgrade head` then `downgrade base` returns to an identical schema
  (reversible); autogenerate detects no drift against the models.
- **benchmark:** bulk-insert 10k activities + ~20k relationships within budget; load full
  adjacency for the project within the CPM budget.

## Public dataset for validation
The schema itself is validated with synthetic networks from the test-data factory (Roadmap
§4.3); its structural shape is cross-checked when the import component loads the public sample
schedules (see `import-mpxj.md`). No external dataset is strictly required here.

## Performance budget
- Bulk insert 10k activities < 5 s (local Postgres).
- Load full network adjacency for 10k activities < 200 ms (feeds the CPM budget).

## Definition of done
All six categories green; Alembic reversible with no drift; baseline-immutability and
provenance contract tests pass; coverage on the schema module ≥ 90%.
