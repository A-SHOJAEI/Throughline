# Component: Persistence — SQLAlchemy-backed store (Phase A1)

## Purpose
Wire the canonical Postgres schema (already built + migrated in Phase 0) into the API runtime so the
claims-grade **domain data survives a process restart**. Phase 0 proved persist+reload and migration
drift-freedom at the ORM level; A1 adds the **runtime repository** the served app uses, a true
**process-restart** round-trip (dispose the engine, reconnect, read identical), connection pooling, and
migrations-on-boot.

## Locked decisions that apply
ADR 0002 (PostgreSQL is the system of record; SQLAlchemy + Alembic), ADR 0001 (approved baselines
immutable — already enforced by a `BaselineVersion` ORM event listener), ADR 0007 (provenance/identity).
No ADR conflict.

## Scope (precise — no overclaiming)
A1 persists and serves the **authoring domain + baselines**: the `Project` graph (activities, calendars,
relationships) and `BaselineVersion`. The served **authoring-read + CPM** path (`GET /projects`,
`/projects/{id}`, `/activities`, `/relationships`, `/cpm`, `/health`) runs against Postgres via the new
store. **Explicitly sequenced to their own components (documented, not hidden):** progress + portfolio +
compare store persistence (a follow-up paired with the progress/controls persistence step), **job +
idempotency durability → A2** (Redis-backed queue, not a relational store), and the **persisted
narrative/audit trail → A7**. A1 does NOT claim "no in-memory store anywhere"; it claims the authoring +
baseline domain is durable and served from Postgres.

## Behavior / interface
- **`persistence.make_engine(url, …)`** — a pooled SQLAlchemy `Engine` (`pool_pre_ping`, sized pool).
- **`persistence.run_migrations(url)`** — `alembic upgrade head` programmatically (migrations-on-boot).
- **`persistence.schema_drift(engine)`** — autogenerate-compare models vs the live schema; `[]` ⇒ no drift.
- **`persistence.SqlAlchemyStore(engine)`** — repository with the same surface the API uses:
  `add_project(project) -> id`, a `.projects` mapping view (`get(id)`, `items()`) returning **detached,
  fully-eager-loaded** `Project` graphs the CPM engine can traverse without a live session;
  `add_baseline(project_id, *, status, snapshot, approvals)` + a `.baselines` mapping view; `approve_baseline`.
- **`create_app(store=SqlAlchemyStore(...))`** serves the authoring-read/CPM endpoints from Postgres with
  identical responses to the in-memory store (parity).

## Tests to write FIRST (real Postgres via testcontainers — Docker required)
- **restart round-trip (the gate):** persist a project (+ an approved baseline) through one `Engine`;
  **dispose it**; create a **new** `Engine` to the same database; load the project; assert the reloaded
  graph yields an **identical CPM result** (project finish, critical set, total floats) and an identical
  baseline (status, snapshot bytes, approvals). Proves restart-safety, not just same-session reload.
- **migrations-on-boot drift-free:** `run_migrations(url)` on a fresh database leaves `schema_drift == []`.
- **API parity:** `create_app(store=SqlAlchemyStore(engine))` → the authoring-read/CPM endpoints return
  the same payloads as the in-memory app for the same seeded project (persisted to PG).
- **immutability persists (ADR 0001):** approve a baseline, then attempt to mutate it through the store →
  `BaselineImmutableError`, across a reload.

## Definition of done
The authoring + baseline domain persists and survives a process restart (round-trip identical CPM +
baseline); migrations run on boot and are drift-free; the served authoring-read/CPM path runs on Postgres
with response parity; baseline immutability holds in the database. Coverage ≥90% on `persistence.py`.
Remaining served-path stores are sequenced (A2 jobs, A7 audit/narrative, progress/controls follow-up) and
listed in the exit report — not silently left in memory.
