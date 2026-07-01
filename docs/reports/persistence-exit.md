# A1 Exit Report — Persistence (SQLAlchemy-backed store)

Phase A, component A1 (runbook §3). The canonical Postgres schema (built + migrated in Phase 0) is now
wired into the API runtime: the authoring domain + baselines persist and **survive a process restart**,
served from Postgres, with migrations-on-boot, drift-freedom, and ADR-0001 immutability enforced in the
database. Strict TDD; dual self-review gate. Verified on **real Postgres** (testcontainers; Docker up).

## Scope (precise — not overclaimed)
Persisted + served from Postgres: the `Project` graph (activities, calendars, relationships, WBS) and
`BaselineVersion`; the served authoring-read/CPM path (`/projects`, `/projects/{id}`, `/activities`,
`/relationships`, `/cpm`, `/health`). **Sequenced to their own components (documented in-memory shims,
not silently dropped):** jobs + idempotency → **A2** (Redis queue); narrative + audit trail → **A7**;
progress + portfolio + compare → a follow-up persistence pass. A1 does **not** claim "no in-memory store
anywhere"; it claims the authoring + baseline domain is durable and served from Postgres.

## What changed
- `persistence.py`: `make_engine` (pooled, `pool_pre_ping`), `run_migrations` / `downgrade_base`
  (alembic), `schema_drift` (autogenerate-compare), and `SqlAlchemyStore` — `add_project` / `get_project`
  / `list_projects` (detached, fully eager-loaded graphs incl. WBS), `add_baseline` / `get_baseline` /
  `approve_baseline` (governed draft→approved) / `mutate_baseline`. `expire_on_commit=False` so returned
  objects stay usable outside a session.
- Drop-in with `create_app(store=SqlAlchemyStore(engine))` via `.projects` / `.baselines` views.

## Commits
`<spec>` docs · `971dd0c`-area test RED · `feat(persistence)` GREEN · `fix(persistence)` review fixes.

## Acceptance numbers (real, measured on Postgres)
| Gate | Result |
|---|---|
| **Restart round-trip** (dispose engine → new engine → reload) | identical CPM (`project_finish`, critical set, full total-float map) + identical baseline (status/snapshot/approvals). Verifier independently confirmed via a 3rd raw `psycopg` connection that rows are on disk (`project=1, activity=3, relationship=2, calendar=2`) and the reloaded object is **not** the original (`p2 is p → False`). |
| **Migrations-on-boot drift-free** | `run_migrations` on a fresh DB → `schema_drift == []`. |
| **API parity** | `/projects`, `/activities`, `/cpm`, `/health` served from the SQL store match the engine values. |
| **Immutability across a restart** | draft→approved via `approve_baseline`, restart, then `mutate_baseline` on the persisted approved row raises `BaselineImmutableError`; a **draft** baseline mutates freely (listener is selective, not theatre). |
| **Coverage** | `persistence.py` **98%** (≥90% gate). |
| **Full functional suite** | **334 passed, 1 skipped** (`-m "not benchmark"`); `tests/persistence` + `tests/schema` green together (no shared-container poisoning). |

## Self-gating result
- **code-reviewer:** initial **NEEDS-WORK** (immutability test didn't cross a reload; spec listed
  `approve_baseline` but impl had only `mutate_baseline`; allowed draft→approved untested). Fixed; re-review
  **PASS** ("prior NEEDS-WORK CLEARED").
- **verifier (falsification):** **GATE HOLDS** — proved the restart is real (separate engine, on-disk rows,
  non-identical object), non-vacuous parity (non-empty critical set, non-zero floats on a harder fixture),
  100%→98% coverage, no weakened/poisoned tests; flagged one wart (`Activity.wbs` lazy-load on the detached
  graph) which was then fixed by eager-loading WBS.
- **Self-gating rule:** (dual PASS) ∧ (thresholds met) ∧ (no weakened test) — **met.**

## Open / sequenced (honest)
- **Jobs + idempotency durability → A2** (Redis-backed queue; not a relational store).
- **Narrative + persisted audit trail → A7.**
- **Progress + portfolio + compare persistence** → a follow-up pass (paired with the controls-persistence
  step) so those served endpoints also run on Postgres. Until then they use documented in-memory shims.
- The full "no in-memory store anywhere in the served path" gate is met for the **authoring + baseline**
  domain now; the remaining stores complete it in the components above.

**Gate: A1 (authoring + baseline persistence + restart-safety) — PASS.**
