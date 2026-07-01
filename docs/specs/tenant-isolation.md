# Component: Tenant Isolation + RBAC (Phase A4b)

## Purpose
Make cross-tenant access **impossible across the API surface**: a principal in tenant A can never read or
act on tenant B's data — *even with an org-wide role* (owner/exec are org-wide **within their tenant**).
Completes A4 alongside A4a (OIDC). WBS-branch scoping + per-job-result access are A4c (sequenced).

## Locked decisions that apply
ADR 0002 (Postgres system of record — `tenant_id` is a column, persisted + migrated), ADR 0005/0006
(boundary enforces guarantees). No conflict.

## Behavior / interface
- **`Project.tenant_id`** (nullable String) — the owning tenant; added by alembic migration `0005`.
- **`Principal.tenant`** — from the token's `tenant` claim (None when absent → legacy single-tenant
  behavior, so existing tokens/tests are unaffected).
- **`_check_project_access(principal, project_id, *, store)`** — enforces, in order: (1) **tenant match**
  — if both `principal.tenant` and the project's `tenant_id` are set and differ → **403** (cross-tenant
  refused, org-wide role notwithstanding); (2) role/project scope — org-wide role OR project in the
  principal's `projects` claim. Applied at **every** project-scoped endpoint.
- **`GET /projects`** lists only the principal's in-scope **and** same-tenant projects.
- **Import stamps the tenant:** `POST /imports` carries the submitter's `tenant` into the job payload;
  the import executor sets `project.tenant_id` so an imported project is owned by the importer's tenant
  (a different tenant cannot then read it).

## Tests to write FIRST (contract)
- **cross-tenant impossible, parametrized over the project-scoped surface:** a tenant-A principal (even
  `owner`) gets **403** on tenant-B's project across `GET /projects/{id}`, `/activities`, `/cpm`,
  `/relationships`, `/health`, `/metrics`, and `POST /forecasts` — while reaching its own tenant's project.
- **list scoping:** `GET /projects` for a tenant-A owner returns only tenant-A projects.
- **import tenant binding:** a tenant-A import yields a project with `tenant_id == A`; a tenant-B principal
  gets 403 reading it.
- **back-compat:** tokens/projects with no tenant behave exactly as before (the whole existing suite green).

## Definition of done
Cross-tenant access is refused across the project-scoped API surface (parametrized), list/own-tenant
scoping holds, imports are tenant-bound, and the migration is drift-free; the existing suite is green
(no-tenant legacy path unchanged). Coverage on the touched code stays ≥90%. (WBS-branch scoping +
per-job-result tenant check → A4c; a `tenant_id` index + portfolio-snapshot tenant tagging → follow-ups
with portfolio persistence.)
