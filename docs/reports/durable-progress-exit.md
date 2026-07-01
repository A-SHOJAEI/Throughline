# Track B.1 Exit Report — Durable progress

Track B, sub-component 1 (durable persistence; gate before Phase E). The progress subsystem
(observations / actuals / transformations / status-periods / activity_pct) — previously an in-memory
`ProgressStore` on `SqlAlchemyStore` explicitly marked "not-yet-persisted" — now **survives a process
restart on real Postgres**. Strict TDD; adversarial verification on testcontainer Postgres.

## What changed
- **`models.ProgressState`** + **migration `0007_progress_state`** (drift-clean) — one per-project JSONB
  snapshot row (`project_id` PK, `payload`, `updated_at`).
- **`progress_repo.dump_project` / `load_into`** — exact dataclass↔JSON round-trip (dates/datetimes via iso,
  `project_id` UUID, `review_state`, `None` fields, `correction`, multi-`candidate_activity`).
- **`SqlAlchemyStore`** — `_hydrate_progress()` loads every snapshot on `__init__`; `persist_progress(pid)`
  upserts after a write (full re-dump, so removals shrink the row); `purge_project(pid)` clears the in-memory
  aggregate **and** deletes the row (D3 erasure stays complete, no resurrection).
- **`InMemoryStore.persist_progress`** — a no-op; the API calls `store.persist_progress(project_id)`
  uniformly after every progress mutation (submit / approve / enter-actuals / open-period / close-period).

## Self-gating result
- **verifier (falsification, real Postgres):** **GATE HOLDS** — 50 checks, 0 failures. Confirmed: the
  aggregate survives a restart for 2 projects (incl. a `datetime` status_ts); the **JSONB round-trip is
  exact** (datetime-vs-date preserved via the `len==10` branch, `closed_at`/`closed_by`, `None` est_pct/
  measured_qty/location/implicated_guid, `correction`, multi candidate_activity, UUID project_id, floats);
  `persist_progress(pid)` flushes one project without clobbering others; an approved low-confidence obs
  persists the resulting ActualEvent + activity_pct + transformation; per-project scoping holds; `purge_project`
  deletes the row + clears memory so a re-persist can't resurrect it; full re-dump shrinks on removal (no
  stale lingering); `schema_drift == []`; `0007` downgrades cleanly.
- **Documented limitations (honest, non-falsifying):**
  1. **Single-writer / load-on-init semantics.** This is correct + restart-safe for a single API process (the
     MVP/default deploy). Multiple concurrent API replicas each hold their own in-memory aggregate, so a
     write on replica A isn't visible to replica B until B restarts — true multi-replica concurrency needs
     per-request DB reads (a normalized-table repository refactor), noted as the next persistence step.
  2. `persist_progress()` (no arg) discovers projects from `observations ∪ periods`, not `actual_events` —
     unreachable in practice (every ActualEvent is created in `_apply` only after its parent Observation is
     stored for the same project), but the discovery set is structurally narrower than the dumped data.
- **Self-gating rule:** restart-safety proven on real Postgres, exact round-trip, erasure-complete,
  drift-clean, no weakened test — **met.** (Single thorough adversarial gate; this is a focused persistence
  layer and the verification covered the correctness + design concerns.)

## Tests
4 durable-progress tests (round-trip; restart-survival on testcontainers PG; per-project scoping + purge no
resurrection; InMemoryStore no-op) + the existing drift test now validating migration 0007 == ORM. Full
suite green.

## Open / sequenced (remaining Track B, before Phase E)
- **B.2** — persist **forecasts + scenarios** (the `ForecastVersion`/`Scenario` ORM tables already exist;
  wire `SqlAlchemyStore.add_forecast` + scenario persistence + restart tests).
- **B.3** — the **D3 SQL deferrals**: `SqlAlchemyStore.export_tenant` / `purge_tenant` (the in-memory
  versions exist; the API `/tenant/*` endpoints need the SQL store to implement them) + **Postgres
  row-level-security** + enforced retention.
- Then **Phase E** (OSS release prep) → `RELEASE-READINESS.md` → STOP.

**Gate: Track B.1 (durable progress) — PASS.** The reality-capture / status-update state is now durable
across a restart on real Postgres, with exact round-trip and complete erasure.
