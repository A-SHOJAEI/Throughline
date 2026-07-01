# Hardening Exit Report — Tenant fail-closed mode + backfill (A4b S2)

Hardening pass (pre-V/D), sub-component 1. Closes the documented A4b residual (`BLOCKERS.md` S2):
tenant isolation was **fail-open** (an untagged resource was visible to a tenant'd principal — correct for
the single-tenant default, unsafe for a real multi-tenant deployment). This adds a **config-flagged
fail-closed (strict) mode** + a **backfill helper**, so an operator backfills `tenant_id` then flips strict
on, denying a tenant'd principal any untagged/cross-tenant resource — without breaking the legacy
single-tenant path. Strict TDD; dual self-review (the verifier tasked with a cross-tenant/untagged leak in
strict mode).

## What changed
- **`api._tenant_value_ok(principal_tenant, resource_tenant, *, strict=False)`** — the single tenant rule:
  no-tenant principal → unconstrained (both modes); strict → exact-match only (untagged/cross denied); else
  fail-open (untagged visible, cross-tenant denied). `_same_tenant` + `_job_tenant_ok` delegate to it.
- **Uniform strict coverage** (the review fix): threaded through `_check_project_access` (every
  project-scoped endpoint incl. period/baseline), the `/projects` list filter, the **`/portfolio`** filter,
  and **`_job_tenant_ok`** (the 3 job status/result/scenario-promote sites).
- **`create_app(strict_tenant=False)`** sets `store.strict_tenant`; `_app_from_env` honors
  `TL_STRICT_TENANT` (`1/true/yes`). Default **off** (no behavior change).
- **`persistence.backfill_tenant(engine, *, tenant) -> int`** — stamps `tenant_id` on every NULL-tenant
  project (transactional, idempotent, returns the count); the pre-flip ops step.

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| Strict denies untagged + cross-tenant, allows same | verifier: **66 probes** — `/projects/{id}`, activities, cpm, relationships, health, metrics, flowline, export, baselines, `/portfolio`, jobs(status/result/promote) → untagged + globex all **403/404**, acme **200**, in strict |
| `/portfolio` under strict | only the acme snapshot (count 1); lax includes the legacy untagged (count 2) |
| job-result/status/promote under strict | acme job 200; untagged + globex job **404**; lax keeps untagged readable, cross-tenant still denied |
| Default (fail-open) unchanged — no regression | untagged → 200, cross-tenant → 403 (exact prior A4b); full `-m "not benchmark and not slow"` **489 passed** |
| `_tenant_value_ok` matrix | all (principal∈{None,acme} × resource∈{None,acme,globex} × strict∈{T,F}) correct; no-tenant principal unconstrained both modes |
| Backfill (real Postgres) | stamps only the NULL-tenant rows (returns the count), leaves tagged rows, idempotent (2nd call → 0) |
| RED-first / no weakened test | test commit precedes each impl commit; test files byte-identical RED→impl |

## Self-gating result
- **Round 1:** verifier **GATE HOLDS**; code-reviewer **NEEDS-WORK** — the spec promised strict coverage on
  `/portfolio` + job-result, but those two surfaces were left fail-open (a real strict-mode leak vs the DoD).
- **Fix (test-first):** unified the rule into `_tenant_value_ok` and threaded `strict` into `/portfolio` +
  `_job_tenant_ok` (3 sites) with RED tests first.
- **Round 2 (re-gate):** both subagents **PASS / GATE HOLDS** — no surface the spec covers remains
  fail-open in strict mode; default unchanged; 489 suite green; RED-first; no weakened test.
- **Out of scope by design (both flagged, accepted):** `GET /audit` is an **always-fail-open provenance
  read** of the principal's own-tenant events — not a resource-access gate; cross-tenant audit is still
  excluded. Not in the spec's strict surface; noted as a conscious decision (a future tightening if desired).
- **Self-gating rule:** (dual PASS) ∧ (every threshold met) ∧ (no weakened test) — **met** (after round 2).

## Open / sequenced (remaining hardening sub-components)
The hardening pass continues with: **durable persistence** of the progress/scenario/forecast/period
subsystem in `SqlAlchemyStore` (the largest item — its own focused pass; testcontainers Postgres verified
working), **A4c WBS-branch RBAC**, and the **report-package download endpoint + ReportPackage UI**. Then
Phase V → D → E.

**Gate: tenant fail-closed mode + backfill (A4b S2) — PASS.** BLOCKERS S2 resolved.
