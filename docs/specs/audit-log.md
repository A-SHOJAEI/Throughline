# Component: Persisted Audit Log (Phase A7a)

## Purpose
Claims-grade auditability (ADR 0006/0001): **every state-changing action emits a persisted audit row**
with provenance — who did what, to which entity, when, in which tenant — so "where did this number come
from?" is answerable in **one query**. Telemetry (Prometheus metrics, structured JSON logs, OTel traces,
error-tracker) is A7b.

## Locked decisions that apply
ADR 0002 (Postgres system of record — the audit trail persists + survives restart), ADR 0006 (compliance
is first-class), ADR 0001 (provenance on every auto-derived value). No conflict.

## Behavior / interface
- **`AuditEvent`** (Postgres table; alembic migration): `id, ts, actor, tenant, action, entity_type,
  entity_id, detail (JSONB)`.
- **Store:** `record_audit(*, actor, tenant, action, entity_type, entity_id, detail)` +
  `audit_query(*, entity_id=None, tenant=None, action=None) -> list` (newest-first). `InMemoryStore`
  keeps an in-memory list (offline/CI); `SqlAlchemyStore` persists rows + queries (survives restart).
- **Wiring:** every state-changing endpoint records one event — import/forecast/scenario submit,
  narrative approve, baseline patch, progress submit + approve.
- **`GET /audit?entity_id=&action=`** — returns the trail the principal may see, **tenant-scoped**
  (a tenant sees only its own events). Provenance-in-one-hop: filter by `entity_id`.

## Tests to write FIRST (contract)
- **every state-changing action emits a row:** approve a narrative / submit an import / approve progress →
  a queryable `AuditEvent` with the right `actor`, `action`, `entity_type`, `entity_id`, `tenant`.
- **provenance in one hop:** `GET /audit?entity_id=<id>` returns that entity's events (newest-first).
- **tenant-scoped:** tenant A cannot see tenant B's audit events.
- **persisted + restart-safe** (SqlAlchemyStore): an audit row written via one engine is readable via a
  fresh engine.
- **read endpoints emit nothing:** a GET does not create an audit row (only state changes do).

## Definition of done
Every state-changing action persists an audit row with provenance; the audit trail is queryable in one
hop, tenant-scoped, and survives a restart; the migration is drift-free; the existing suite stays green.
Coverage ≥90% on the touched code. (Prometheus `/metrics`, JSON logging, OTel traces, error-tracker → A7b.)
