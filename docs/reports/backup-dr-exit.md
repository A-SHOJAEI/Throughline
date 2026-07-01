# A8 Exit Report — Backups / DR

Phase A, component A8 (runbook §3). A tested **backup → wipe → restore** cycle that reproduces the
canonical data exactly, + production `pg_dump`/`pg_restore` scripts with a documented RPO/RTO. Strict TDD;
dual self-review (a verifier tasked with finding data the backup doesn't reproduce — which it did, twice,
before the fixes).

## What changed
- `scheduling_platform.backup`: `dump(engine)` / `restore_snapshot` / `backup(engine, path)` /
  `restore(engine, path)` — a generic, FK-ordered dump of every `Base.metadata` table to a durable pickle
  artifact, restored as wipe (reverse FK order) + reinsert (FK order, **self-referential rows
  parents-first** via `_order_rows`) in one transaction. Imports `models` so a standalone import registers
  every mapper; refuses to write an empty backup.
- `deploy/backup.sh` / `deploy/restore.sh`: `pg_dump --format=custom` / `pg_restore --clean --if-exists
  --single-transaction` to/from object storage (production ops). **RPO ≤ 24h** (nightly; tunable ≤ 1h),
  **RTO ≤ 1h** — documented in `docs/specs/backup-dr.md`.

## Acceptance numbers (real, measured on Postgres)
| Gate | Result |
|---|---|
| backup → wipe → restore reproduces data | seed project graph + WBS hierarchy + approved baseline + audit → backup → drop+recreate (genuinely emptied) → restore → identical CPM, baseline (status/snapshot/approvals), audit, and WBS parent links |
| durable artifact | a real on-disk pickle (size > 0), restorable from a fresh process (verifier) |
| full fidelity | verifier compared all 21 tables row-by-row (UUID/datetime/Decimal/JSONB) — exact, no drift |
| self-FK ordering | deep root→a→b→c→d chains restore under 5 shuffled/child-first orders; cycle-safe |
| standalone import | a fresh interpreter importing only `backup` populates `Base.metadata` (21 tables) |
| coverage | `backup.py` **97%** |
| full functional suite | **389 passed, 1 skipped** |

## Self-gating result
- **code-reviewer + verifier:** both initially **FALSIFIED / NEEDS-WORK** on two real, reproduced blockers:
  **B1** — a standalone `import backup` left `Base.metadata` empty, so `dump()` silently wrote an empty
  backup (the `size>0` check still passed) — catastrophic for DR; **B2** — restore violated the
  non-deferred self-FKs (`wbs_node`/`location_zone`) when scan order put a child before its parent,
  aborting the whole restore for any project with a WBS/zone hierarchy.
- **Fixed (owned, not deferred):** import `models` in `backup.py` + empty-schema guard (B1);
  topological `_order_rows` so self-referential parents insert first (B2). Re-review: **both CLEARED →
  PASS**; re-falsification: **GATE HOLDS** (deep chains + shuffles all restore; full fidelity confirmed).
- **Self-gating rule:** (dual PASS) ∧ (thresholds met) ∧ (no weakened test — tests only strengthened) — **met.**

## Open / sequenced
- Scheduled object-storage delivery (the cron `backup.sh` → S3/GCS) is deploy/CI-exercised (pg_dump lives
  in the Postgres/backup image); WAL archiving for sub-hour RPO is an ops tuning option.

**Gate: A8 (backups/DR) — PASS.** This is the last Phase A component.
