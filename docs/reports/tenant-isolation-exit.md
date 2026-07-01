# A4b Exit Report — Tenant Isolation + RBAC

Phase A, component A4b (the tenancy half of A4; runbook §3). **Cross-tenant access is impossible across
the project-scoped API surface and job results** — even for org-wide roles (owner/exec are org-wide
*within their tenant*). With A4a (OIDC), this completes A4's gate ("isolation holds across the whole API
surface"). WBS-branch RBAC is **A4c** (sequenced). Strict TDD; dual self-review (one verifier tasked
with finding a cross-tenant leak).

## What changed
- `Project.tenant_id` (nullable; alembic migration `0005`, drift-free) + `Principal.tenant` (from the
  `tenant` claim).
- `_check_project_access(principal, project_id, *, store)` — **tenant match first** (`_same_tenant`),
  before role/scope; `store` is **required** (no fail-open if omitted). Threaded through **every**
  project-scoped endpoint (path-keyed and record-id-keyed: baseline/narrative/progress/compare).
- `GET /projects` and `GET /portfolio` filtered by tenant; `POST /imports` binds the imported project to
  the submitter's tenant (import executor stamps `tenant_id`).
- **Job results are tenant-scoped:** forecast/scenario/import jobs carry the submitter's tenant;
  `InlineJobQueue` + `RedisJobQueue` store it (`job_tenant`); `GET /jobs/{id}` and `/result` **404**
  cross-tenant.
- Legacy no-tenant tokens/projects/jobs are unconstrained (back-compat; the whole existing suite green).

## Acceptance numbers (real, measured)
| Gate | Result |
|---|---|
| **Cross-tenant GET refused (parametrized)** | a tenant-A owner → **403** on tenant-B's project across `{id}`, `/activities`, `/cpm`, `/relationships`, `/health`, `/metrics`; reaches its own. |
| **Cross-tenant compute/record-id refused** | `POST /forecasts` 403; baseline PATCH 403; verifier independently confirmed `/scenarios`, `/progress*`, `/narratives/{id}`(+approve), `/versions/{id}`, `/compare`, `/flowline` all 403 cross-tenant. |
| **Job-result isolation** | tenant-A forecast job → 200 for A, **404** for B on `/jobs/{id}` and `/result` (tenant stored on the job in both queues). |
| **List + portfolio scoping** | `GET /projects` and `/portfolio` return only the principal's tenant. |
| **Import tenant binding** | an A-imported project has `tenant_id == "acme"` (verified end-to-end through the real MPXJ path); B is refused. |
| **org-wide within tenant** | the tenant check precedes the org-wide bypass — owner/exec never cross tenants. |
| **Migration** | `0005` drift-free; legacy no-tenant path unchanged. |
| **Coverage** | `api.py` **95%** (≥90%). |
| **Full functional suite** | **369 passed, 1 skipped**. |

## Self-gating result
- **code-reviewer:** initial **NEEDS-WORK** — B1 (job-result endpoints had no tenant check → cross-tenant
  read of forecast output), S1 (portfolio org-wide leak), S3 (`store=` optional → fail-open). Fixed
  (job tenant on both queues + 404; portfolio tenant filter; `store` required); re-review **PASS**
  ("all three CLEARED").
- **verifier (falsification):** **GATE HOLDS** — **0 hard leaks** on the project-scoped surface;
  independently probed every record-id endpoint (all 403). The two non-403 paths it found
  (portfolio org-wide, job-result) were then closed.
- **Self-gating rule:** (dual PASS) ∧ (thresholds met) ∧ (no weakened test) — **met.**

## Open / sequenced (documented in BLOCKERS.md — not silent)
- **`tenant_id` backfill + fail-closed flip (S2):** `_same_tenant` is intentionally fail-open for
  legacy/None-tenant data (back-compat); migration 0005 has **no backfill**, so pre-existing rows are
  cross-readable. Before real multi-tenant prod: backfill + flip to fail-closed behind a flag.
- **A4c — WBS-branch RBAC scoping** (branch-scoped principals) — not yet built.
- **`_check_project_access` double project load (N1)** on the SQL store — pass the loaded `proj` to
  collapse to one load (perf; correctness unaffected).
- **Portfolio snapshot tenant tagging at the source** (pairs with portfolio persistence).

**Gate: A4b (tenant isolation) — PASS.** With A4a, **A4 (authN/Z + multi-tenancy) is met for the
project-scoped + job surface**; A4c (WBS-branch) is the remaining RBAC refinement.
