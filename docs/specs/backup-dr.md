# Component: Backups / DR (Phase A8)

## Purpose
A tested **backup → wipe → restore** cycle that reproduces the data exactly, plus a documented RPO/RTO
(ADR 0002: Postgres is the system of record). Two complementary mechanisms:
- **App-level logical backup** (`scheduling_platform.backup`) — a portable, FK-ordered dump/restore over
  the canonical schema, **fully testable** in CI (no external client). This is the gate's round-trip.
- **Production `pg_dump`/`pg_restore`** to object storage (`deploy/backup.sh` / `deploy/restore.sh`) — the
  standard ops tool, run from the Postgres image / a backup sidecar (pg_dump lives there); deploy-exercised.

## Behavior / interface
- **`backup(engine, path)`** — dump every canonical table (in `Base.metadata.sorted_tables` order) to a
  durable artifact at `path` (pickle, which round-trips UUID/datetime/Decimal/JSONB exactly).
- **`restore(engine, path)`** — wipe (delete all rows, reverse FK order) then reinsert from the artifact
  in FK order. Idempotent: restoring onto a wiped DB reproduces the exact rows.
- **RPO/RTO** documented (see below); the production cron runs `pg_dump` on a schedule to object storage.

## RPO / RTO (documented target)
- **RPO ≤ 24h** by default (nightly `pg_dump`), tunable to ≤ 1h with more frequent dumps / WAL archiving.
- **RTO ≤ 1h**: `restore.sh` pulls the latest dump from object storage and `pg_restore`s it.
- The app-level `backup`/`restore` additionally supports app-aware/point-in-time logical snapshots.

## Tests to write FIRST
- **round-trip reproduces data exactly:** seed a project graph + an approved baseline + an audit row →
  `backup` to a file → drop+recreate the schema (wipe) → `restore` → the reloaded project yields an
  identical CPM result, the baseline (status/snapshot/approvals) is identical, and the audit row is
  present. (Real Postgres via the testcontainer.)
- **artifact is durable:** the backup is a file on disk (survives the process), not just in memory.

## Definition of done
A backup→wipe→restore cycle reproduces the canonical data exactly (golden round-trip on real Postgres);
a durable artifact is written; `pg_dump`/`pg_restore` scripts + an RPO/RTO doc exist for production; the
existing suite stays green; coverage ≥90% on `backup.py`. (Scheduled object-storage delivery is
deploy/CI-exercised, like the compose stack.)
