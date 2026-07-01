# A7a Exit Report — Persisted Audit Log

Phase A, component A7a (the auditability half of A7; runbook §3). **Every state-changing action emits a
persisted, provenance-bearing audit row** (ADR 0006/0001): who, in which tenant, did what, to which
entity, when. The trail is queryable in one hop, tenant-scoped, and survives a restart. Telemetry
(Prometheus/JSON-logs/OTel/error-tracker) is A7b. Strict TDD; dual self-review (a verifier tasked with
finding an unaudited state change or a cross-tenant audit leak).

## What changed
- **`AuditEvent`** table (`id, ts, actor, tenant, action, entity_type, entity_id, detail`); migration
  `0006` (drift-free).
- **Store:** `record_audit(...)` + `audit_query(entity_id=, tenant=, action=)` (newest-first) on both
  `InMemoryStore` (in-memory; offline/CI) and `SqlAlchemyStore` (persists + reads across a fresh engine).
- **Every state-changing endpoint** records a row via `_audit`: forecast/scenario/import submit, baseline
  patch, narrative approve, progress submit + approve — all **after** the action + the 403/409 guards
  (no false-success rows).
- **`GET /audit?entity_id=&action=`** — the trail, **tenant-scoped** (a tenant sees only its own or
  legacy-untagged rows; the scoping is in Python so legacy rows stay visible).
- **import.complete provenance** (gap fix, see below): the import executor records a row keyed by the new
  project id, so an imported project is auditable by `entity_id=<project>`.

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| Every state change emits a queryable row (right actor/action/entity/tenant) | verified across all 7 mutating endpoints (reviewer + verifier enumerated) |
| Reads emit nothing | a GET creates no row (tested) |
| Provenance in one hop | `GET /audit?entity_id=X` → X's events newest-first |
| Tenant-scoped | tenant A cannot see tenant B's events (tested); entity_id-guessing is closed |
| No false rows | rejected paths (409 immutable baseline, 409 rejected narrative, 409 bad transition, 403) log nothing (verifier-probed) |
| Persisted + restart-safe | a row written via one engine read via a fresh engine + a raw `SELECT` on disk (verifier); `detail` JSONB round-trips |
| Migration drift-free | `0006` matches the model column-for-column |
| Coverage | `api.py` **94%**, `persistence.py` **90%** (≥90%) |
| Full functional suite | **378 passed, 1 skipped** |

## Self-gating result
- **code-reviewer:** **PASS** (no BLOCKER/SHOULD-FIX). Confirmed completeness, tenant scoping consistent
  with A4b, correct audit-after-action ordering, drift-free migration, JSONB round-trip. Two NITs.
- **verifier (falsification):** **GATE HOLDS** — could not find an unaudited state change or a cross-tenant
  leak; proved persistence on disk via a raw connection; rejected paths log nothing; 93–94% coverage; no
  weakened test (RED-first history).
- **Gap fixed (per the "fix what you find" standard):** both flagged that an imported project wasn't
  auditable by its project id — added the `import.complete` row keyed by project id, attributed to the
  submitter, tested end-to-end on the real XER.
- **Self-gating rule:** (dual PASS) ∧ (thresholds met) ∧ (no weakened test) — **met.**

## Open / sequenced
- **A7b — telemetry:** Prometheus `/metrics` (budgets + counters), structured JSON logging, OpenTelemetry
  traces, error-tracker (Sentry) hook. (The audit half — the claims-grade core — is done here.)
- Legacy `tenant=None` audit rows/principals are unconstrained by design (back-compat with A4b's
  fail-open allowance; the IdP is the trust boundary).

**Gate: A7a (persisted audit log) — PASS.** A7b (telemetry) completes A7's "auditability + telemetry".
