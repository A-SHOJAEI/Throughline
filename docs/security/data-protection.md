# Data protection & tenancy posture (D3)

How tenant data is protected in transit and at rest, isolated between tenants, and managed across its
lifecycle. Items marked **[Track B]** depend on durable persistence and are tracked in `BLOCKERS.md`.

## In transit (TLS)
- TLS is terminated at the ingress/load balancer; the app advertises it with **HSTS** when `TL_HSTS=1`
  (D2). Setting `TL_REQUIRE_HTTPS=1` makes the app **refuse plaintext** (HTTP) requests with `400` — it
  reads `X-Forwarded-Proto` from the proxy (falling back to the URL scheme). Health/readiness/metrics probes
  are exempt so cluster checks still work over the pod network.
  - **Trust assumption (load-bearing):** this control trusts `X-Forwarded-Proto`. It is sound **only** when
    the ingress/proxy **sets or overwrites** that header and is the **sole** network path to the app (the
    app is not directly reachable). A client that can reach the app directly could forge
    `X-Forwarded-Proto: https`. Deploy behind an ingress that strips inbound `X-Forwarded-*` and re-sets it,
    and keep the app on a private network — the standard reverse-proxy posture.
- No tokens or secrets are logged; the audit trail records actor/action/entity, not credentials.

## At rest
- **Database (Postgres, ADR 0002):** encryption-at-rest is provided by the storage layer — managed-Postgres
  TDE or an encrypted volume (LUKS/cloud disk encryption). Backups (`deploy/backup.sh` → object storage) use
  the object store's server-side encryption (SSE). This is a deployment responsibility documented here; the
  app assumes an encrypted volume.
- **Secrets:** the JWT secret / OIDC config / DB URL come from the environment or a secret manager — never
  committed (bandit B105 is clean; the `change-me` default is a fail-closed sentinel that authenticates
  no one). Object/file storage credentials likewise.
- **PII:** the platform stores schedule/engineering data + actor identifiers (sub/email from the IdP), not
  end-user PII beyond the authenticated actor. Narrative evidence is by-value (ADR 0007) and tenant-scoped.

## Tenant isolation
- Every project-scoped read/write goes through the A4b tenant gate (`_tenant_value_ok`); **strict mode**
  (`TL_STRICT_TENANT=1`) is fail-closed — a tenant'd principal is denied any untagged or cross-tenant
  resource. The D3 cross-tenant sweep test exercises this over the whole live route table; D2's `_job_access_ok`
  closes the job-result IDOR. **[Track B]** Database-level **row-level security** (a `tenant_id` RLS policy
  enforced in Postgres, defense-in-depth beneath the app gate) lands with durable persistence.

## Data lifecycle (retention / portability / erasure)
- **Export (portability):** `GET /tenant/export` (owner/exec) returns a JSON bundle of every record owned by
  the caller's tenant (projects + baselines + narratives + forecasts + portfolio + locations + audit).
- **Erasure (right-to-be-forgotten):** `POST /tenant/erasure` (owner-only; body must echo
  `{"confirm_tenant": "<id>"}`) purges all of the tenant's projects + dependents + audit rows and returns the
  per-kind counts; a governance tombstone (`tenant.erasure` + counts) is written last. The legacy/null tenant
  cannot be bulk-erased.
- **Retention:** time-bounded retention (auto-purge after N days, audit-log retention windows) is a policy
  layer over `purge_tenant`. **[Track B]** Enforced retention on the persisted store (scheduled purge +
  retention columns) lands with durable persistence; today erasure is on-demand via the endpoint.

## External / post-launch (non-blocking)
- Third-party penetration test and a SOC 2 / ISO 27001 program are post-launch (tracked in `SECURITY.md`,
  D5). The automated supply-chain (D1) + app-security (D2) + this posture are the pre-launch baseline.
