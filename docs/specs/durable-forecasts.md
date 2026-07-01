# Component: Track B.2 — Durable forecasts

## Purpose
Persist promoted **forecasts** so they survive a restart (Track B, before Phase E). `SqlAlchemyStore` has no
`add_forecast` / `forecasts` — so `promote_scenario` (`store.add_forecast`, api.py) would `AttributeError` on
the production store, and any promoted forecast is lost on restart. The `forecast_version` ORM table already
exists + is migrated (the drift test is green), so this is pure store wiring — **no new migration**.

Scenarios run as async **job results** (the rcpsp queue) and are promoted into forecasts; there is no
separate runtime scenario store, so the `scenario` ORM table stays reserved (not invented usage here). Thus
B.2 = durable forecasts.

## Behavior / interface (`SqlAlchemyStore`)
- `add_forecast(project_id, artifact) -> str` — insert a `ForecastVersion` row (`payload = artifact` JSONB,
  `status = artifact.get("status", "forecast")`, `data_date` if the artifact carries one); return `str(id)`.
  ADR 0001: a forecast is **never** a baseline — this writes only `forecast_version`.
- `forecasts` — a read view exposing the same shape as `InMemoryStore.forecasts`
  (`{fid: {"id": fid, "project_id": <uuid>, **payload}}`) via `.items()` + `.get(fid)`, so the export/purge
  (D3) + any reader works identically across both stores.
- `get_forecast(fid)` — convenience single read.

## Tests to write FIRST (`tests/persistence/`)
- **restart-survival (testcontainers Postgres):** `add_forecast` on a `SqlAlchemyStore`, dispose the engine,
  build a new store on the same URL, and the forecast is present with its payload intact (incl. nested
  percentiles/drivers + the project_id).
- **view shape parity:** `SqlAlchemyStore.forecasts.items()` yields the same record shape as
  `InMemoryStore.forecasts` (id + project_id + the artifact fields); `get(fid)` round-trips.
- **promote integration:** a promoted scenario forecast (`scenarios.promote_to_forecast` → `add_forecast`)
  persists + reloads (so `promote_scenario` works on the SQL store, no AttributeError).
- **no drift:** `schema_drift == []` still holds (no schema change; forecast_version already migrated).

## Definition of done
Promoted forecasts are durable on real Postgres (restart-safe); the `forecasts` view matches the in-memory
store's shape so export/purge + readers are store-agnostic; `promote_scenario` works on `SqlAlchemyStore`;
no new migration, drift stays clean; full suite green. No weakened test. Dual-gate + exit report. **Next: B.3**
(the D3 SQL deferrals — `SqlAlchemyStore.export_tenant`/`purge_tenant` + Postgres row-level-security +
retention) before Phase E.
