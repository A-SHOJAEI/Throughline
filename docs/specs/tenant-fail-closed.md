# Component: Hardening — tenant fail-closed mode + backfill (A4b S2)

## Purpose
Close the documented A4b residual (`BLOCKERS.md` S2): `_same_tenant` is **fail-OPEN** — when either the
principal or the resource lacks a `tenant`, access is allowed (intentional back-compat for legacy
single-tenant tokens/projects). That is correct for the single-tenant default, but **unsafe for a real
multi-tenant deployment**, where a principal that carries a tenant must NOT see resources that lack one (or
carry a different one). This component adds a **config-flagged strict (fail-closed) mode** and a **backfill
helper** so an operator can: backfill `tenant_id` on all rows, then flip strict on — denying a tenant'd
principal any untagged/cross-tenant resource — without breaking the legacy single-tenant path. Strict TDD;
dual self-review (the verifier tasked with a cross-tenant/untagged read slipping through in strict mode).

## Behavior / interface
- **`api._same_tenant(principal, project, *, strict=False)`** — unchanged when `strict=False` (fail-open:
  True unless both sides carry a tenant and they differ). When `strict=True`: a principal **with** a tenant
  is allowed **only** a resource whose tenant **equals** it (a `None`/missing resource tenant → **denied**);
  a principal with **no** tenant (legacy single-tenant) remains unconstrained (back-compat).
- **`api.create_app(..., strict_tenant=False)`** — stores the flag on the store (`store.strict_tenant`);
  `_app_from_env` reads `TL_STRICT_TENANT` (`"1"/"true"`). Default **off** (no behavior change to existing
  deployments/tests).
- **`_check_project_access`** and the tenant-filtered list/portfolio reads consult
  `getattr(store, "strict_tenant", False)` and pass it to `_same_tenant` — so strict mode applies uniformly
  across every project-scoped endpoint, the `/projects` + `/portfolio` filters, and job-result/period/baseline
  tenant checks.
- **`persistence.backfill_tenant(engine, *, tenant)` → int** — stamps `tenant_id = tenant` on every
  `project` row whose `tenant_id IS NULL`; returns the count. The pre-flip ops step (so no legacy row is
  orphaned when strict is enabled).

## Tests to write FIRST
- **strict denies untagged + cross-tenant, allows same-tenant:** with `create_app(strict_tenant=True)`, a
  principal `tenant="acme"` → **403** on a project with `tenant_id=None`, **403** on `tenant_id="globex"`,
  **200** on `tenant_id="acme"` (across a project-scoped endpoint + the `/projects` list filtered to only
  same-tenant + `/portfolio`).
- **legacy single-tenant still works in strict mode:** a principal with **no** tenant claim → allowed
  (unconstrained), so a single-tenant deployment that hasn't adopted tenants is unaffected.
- **default (fail-open) unchanged — no regression:** with `strict_tenant=False` (default), the current A4b
  behavior holds (a tenant'd principal still reads a `None`-tenant resource); the full existing suite stays
  green.
- **`_same_tenant` unit matrix:** (principal tenant, resource tenant) × strict ∈ {T,F} → the expected
  allow/deny table.
- **backfill (real Postgres):** seed projects with `tenant_id=None` + some tagged; `backfill_tenant(engine,
  tenant="acme")` sets only the NULL ones, returns the count, and is idempotent (a second call stamps 0).

## Definition of done
A config flag flips tenant isolation from fail-open (default, single-tenant back-compat) to fail-closed
(a tenant'd principal is denied any untagged/cross-tenant resource), applied uniformly across the
tenant-checked surface; a backfill helper stamps legacy NULL tenants on real Postgres; the default path is
unchanged (no regression) and the existing suite stays green; coverage ≥90% on the changed `api.py`/
`persistence.py` paths. This closes BLOCKERS A4b S2; the operator runbook is backfill → set
`TL_STRICT_TENANT=1`.
