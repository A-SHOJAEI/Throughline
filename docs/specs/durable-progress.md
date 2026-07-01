# Component: Track B.1 — Durable progress

## Purpose
Make the **progress subsystem survive a restart** (runbook Track B; gate before Phase E). Today
`SqlAlchemyStore.progress` is an in-memory `ProgressStore` explicitly marked "not-yet-persisted" — so on a
production restart every observation / actual / transformation / status-period is lost. This persists the
progress aggregate to Postgres (load-on-init + flush-after-write), per project, so it survives restart and
gives a per-project row for erasure/RLS. Forecasts/scenarios persistence + the SQL `export_tenant`/
`purge_tenant` + Postgres RLS are the next Track-B sub-components (B.2/B.3).

## Approach
The `ProgressStore` is an **aggregate** the `progress` module mutates by value (dataclass dicts/lists). Rather
than retrofit the (mismatched, FK-based) `actual_event`/`progress_observation` ORM tables, persist the
aggregate as a **per-project JSONB snapshot** (`progress_state(project_id PK, payload JSONB, updated_at)`):
load-on-init reconstructs the `ProgressStore` from all rows; `persist_progress(project_id)` dumps that
project's slice and upserts its row. The in-memory semantics + the `progress` module + the M5/B1 tests are
unchanged. (Normalized per-row tables for ad-hoc query are a future enhancement; the JSONB snapshot is
durable, transactional, restart-safe, and exactly round-trips the dataclasses.)

## Behavior / interface
- **`models` `ProgressState`** + migration `0007_progress_state` (`progress_state` table; `schema_drift` stays
  `[]`).
- **`progress_repo.py`** — `dump_project(store, project_id) -> dict` (the project's observations + its actuals
  + the transformations linking them + its periods + its activity_pct codes, dataclass→JSON with date/uuid
  handling); `load_into(store, project_id, payload)` (JSON→dataclasses, merged into the store).
- **`SqlAlchemyStore`** — `self.progress` is hydrated on `__init__` from every `progress_state` row;
  `persist_progress(project_id=None)` dumps + upserts (one project or all); `purge_project(project_id)` and
  `purge_tenant` also delete the project's `progress_state` row (so erasure stays complete).
- **`InMemoryStore.persist_progress(...)`** — a no-op (it is already durable for its lifetime), so the API
  calls `store.persist_progress(project_id)` uniformly after every progress mutation
  (ingest / approve / reject / enter_actuals / open_period / close_period).

## Tests to write FIRST
- **restart-survival (testcontainers Postgres):** ingest an observation + approve it + open a status period
  via a `SqlAlchemyStore`, `persist_progress`, then build a **new** `SqlAlchemyStore` on the same engine and
  assert the observation, the applied `ActualEvent`, the `activity_pct`, and the open period are all present
  (the data outlived the store instance).
- **round-trip:** `dump_project`→`load_into` on a populated `ProgressStore` reproduces observations/actuals/
  transformations/periods/activity_pct exactly (incl. dates, the project_id type, the review_state).
- **tenant scoping:** a snapshot for project A doesn't carry project B's rows; `purge_project` deletes the
  `progress_state` row (no resurrection on the next hydrate).
- **no drift:** `schema_drift(engine)` is `[]` after the migration (ORM == migrated schema).
- **InMemoryStore.persist_progress** is a no-op that doesn't lose data.

## Definition of done
The progress aggregate survives a store-instance restart on real Postgres (testcontainers); the snapshot
round-trips the dataclasses exactly; per-project scoping + erasure hold; the migration is drift-clean; the
API persists after every progress mutation; `InMemoryStore` stays a no-op. Full suite green. No weakened
test. Dual-gate + exit report. **Next: B.2** (forecasts/scenarios persistence) **+ B.3** (SQL `export_tenant`/
`purge_tenant` + Postgres RLS — the D3 deferrals) before Phase E.
