# Component: D3 — Data protection & tenancy

## Purpose
Protect tenant data in transit and at rest, prove cross-tenant isolation across the whole API, and give a
tenant control over its data lifecycle (export + erasure) — runbook §8 D3. The API-level tenant gate (A4b
strict mode) and headers (D2) already exist; D3 adds transport enforcement, the data-lifecycle capability,
an isolation sweep, and the documented at-rest/retention posture. The **DB row-level-security + persisted
retention** half depends on durable persistence (Track B) and is explicitly deferred + blocker-logged.

## Behavior / interface
- **HTTPS enforcement** — `create_app(require_https=False)` (env `TL_REQUIRE_HTTPS`). When on, a request that
  is not HTTPS (per `X-Forwarded-Proto` behind the ingress, else the URL scheme) is refused **400** (probes
  `/healthz`,`/readyz`,`/metrics` exempt). HSTS (D2) advertises TLS to browsers; this refuses plaintext at
  the edge. Default off (offline/tests are http).
- **Tenant data export** — `GET /tenant/export` (role `owner`/`exec`; tenant-scoped). Returns a JSON bundle
  of every record owned by the caller's tenant: projects (id/name/status), baselines, narratives, forecasts,
  portfolio rows, location maps, and the tenant's audit trail. A no-tenant (legacy) principal exports the
  untagged set. Audited (`tenant.export`).
- **Tenant erasure (right-to-erasure / retention)** — `POST /tenant/erasure` (role `owner`; the caller MUST
  carry a tenant — the null/legacy tenant cannot be bulk-erased; body must echo `{"confirm_tenant": "<id>"}`
  matching the principal's tenant or it is **409**). Purges all of that tenant's projects + dependents
  (baselines/narratives/forecasts/compare/locations/portfolio/progress) and audit rows; returns the per-kind
  counts removed; the erasure itself is audited last (`tenant.erasure`).
- **Store interface** — `InMemoryStore.export_tenant(tenant) -> dict` and `purge_tenant(tenant) -> dict`
  (counts). The SQLAlchemy-backed equivalents land with **Track B** (durable persistence) — deferred.
- **`docs/security/data-protection.md`** — the at-rest + transport + retention posture: TLS termination +
  HSTS + `TL_REQUIRE_HTTPS`; Postgres/disk encryption-at-rest + object-store SSE (deploy responsibility);
  secrets via env/secret-manager (never in code — bandit B105 clean); PII handling; retention/erasure; and
  the Track-B deferral (DB RLS + persisted retention enforcement).

## Tests to write FIRST (`tests/security/`)
- **HTTPS:** with `require_https=True`, an `X-Forwarded-Proto: http` request → 400; `https` → passes;
  probes exempt; default (off) never blocks.
- **export:** an owner of tenant T sees T's projects/baselines/audit in the bundle and **not** another
  tenant's; a non-owner role is 403.
- **erasure:** an owner erases tenant T → T's projects/baselines/narratives/audit are gone and a second
  tenant's data is untouched; a wrong/missing `confirm_tenant` → 409; a no-tenant principal → 403/409 (cannot
  bulk-erase the legacy set); the erasure is itself audited.
- **cross-tenant isolation sweep:** under `strict_tenant=True`, a principal of tenant A is denied (403/404,
  never 200-with-data) on every project-scoped route resolving to tenant B's seeded project — parameterized
  over the live route table (the tenant-axis complement to D2's scope sweep).

## Definition of done
HTTPS enforcement, tenant export, and tenant erasure are implemented on the store interface + API, audited,
and tested; the cross-tenant isolation sweep passes over the live route table; the data-protection posture
doc is written with the Track-B deferral called out; `BLOCKERS.md` records the DB-RLS/persisted-retention
dependency on Track B. Full suite stays green (all new behavior off/opt-in by default). No weakened test.
Dual-gate + exit report. Sequences before D4 (scale/load).
