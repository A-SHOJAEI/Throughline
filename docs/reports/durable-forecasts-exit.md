# Track B.2 Exit Report — Durable forecasts

Track B, sub-component 2. Promoted **forecasts** now survive a restart on Postgres. `SqlAlchemyStore` had no
`add_forecast`/`forecasts`, so `promote_scenario` would `AttributeError` on the production store and any
promoted forecast was lost on restart. Wired to the already-migrated `forecast_version` table — **no new
migration**. Strict TDD; adversarial verification on testcontainer Postgres.

## What changed (`SqlAlchemyStore`)
- `add_forecast(project_id, artifact) -> str` — inserts a `ForecastVersion` row (`payload` JSON-coerced via
  `json.dumps(default=str)` so any date/datetime/uuid is JSONB-safe; typed `data_date` column keeps the real
  date; `status` from the artifact). ADR 0001: writes **only** `forecast_version`, never a baseline.
- `_ForecastView` `forecasts` — `items()`/`values()`/`get()` exposing the **same record shape** as
  `InMemoryStore.forecasts` (`{fid: {"id": fid, "project_id": <uuid>, **payload}}`), so export/purge (D3) +
  readers are store-agnostic; `get()` returns `None` on a missing **or malformed** key (parity with dict).
- `get_forecast` / `list_forecasts`.
- Scenarios stay job-results→forecasts; the `scenario` ORM table is reserved (no invented runtime usage).

## Self-gating result
- **verifier (falsification, real Postgres):** **GATE HOLDS** — 34/37 checks; all 4 headline claims verified:
  (a) a forecast survives a restart with payload exact through the real JSONB round-trip (nested percentiles/
  drivers, int/float/None, project_id back as `uuid.UUID`, fid round-trips); (b) shape parity with
  `InMemoryStore` is exact (key-set equality, no leaked typed columns, `items()` spans projects); (c) the
  promote path persists with **`baseline_version` count 0 / `forecast_version` 1** (ADR 0001); (d)
  `schema_drift == []`, no new migration.
- **Two out-of-contract robustness gaps found → FIXED** (per the standing quality directive): a Python `date`
  object in the artifact payload crashed the JSONB insert (now JSON-coerced to a string); `forecasts.get(
  "not-a-uuid")`/`get("")` raised `ValueError` instead of `None`, diverging from `InMemoryStore`'s dict
  (now guarded → `None`). Regression test added; re-run green.
- **Self-gating rule:** restart-safe on real Postgres, exact shape parity, ADR-0001-clean, drift-clean, no
  weakened test — **met.**

## Tests
4 durable-forecast tests (restart-survival; view-shape parity vs InMemoryStore; promoted-scenario persists;
malformed-key + date-payload hardening) + the existing drift test. Full suite green.

## Open / sequenced (remaining Track B, before Phase E)
- **B.3** — the **D3 SQL deferrals**: `SqlAlchemyStore.export_tenant` / `purge_tenant` (the in-memory
  versions exist; the API `/tenant/*` endpoints need the SQL store to implement them) + **Postgres
  row-level-security** + enforced retention. After B.3, Track B is complete → **Phase E** (OSS release prep)
  → `RELEASE-READINESS.md` → STOP.

**Gate: Track B.2 (durable forecasts) — PASS.** Promoted forecasts are durable + store-agnostic;
`promote_scenario` works on the SQL store.
