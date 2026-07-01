# D3 Exit Report — Data protection & tenancy

Phase D, component D3 (runbook §8). Transport enforcement, tenant data lifecycle (export + right-to-erasure),
a cross-tenant isolation sweep, and the documented at-rest/retention posture. Strict TDD; dual self-review,
with the verifier tasked to find an incomplete erasure or a cross-tenant leak. **The falsification found a
real incomplete-erasure defect — fixed before this gate passed.**

## What changed
- **HTTPS enforcement** — `create_app(require_https=)` + `TL_REQUIRE_HTTPS`: refuses plaintext (reads
  `X-Forwarded-Proto`, else URL scheme) with 400; probes exempt; default off offline. HSTS (D2) advertises
  TLS. The `X-Forwarded-Proto` trust assumption is documented (proxy must set/overwrite it; app private).
- **Tenant export** — `GET /tenant/export` (owner/exec, tenant-scoped): a portability bundle of every record
  the caller's tenant owns (projects/baselines/narratives/forecasts/portfolio/locations/audit); audited.
- **Tenant erasure** — `POST /tenant/erasure` (owner-only; `confirm_tenant` must echo the tenant; the
  legacy/null tenant cannot bulk-erase): purges the tenant's projects + ALL dependents
  (baselines/narratives/forecasts/compare/locations/portfolio/audit + progress
  observations/actuals/**transformations**/periods/activity_pct) and returns per-kind counts; a governance
  tombstone (`tenant.erasure` + counts) is written last.
- **Store interface** — `InMemoryStore.export_tenant`/`purge_tenant` + `ProgressStore.purge_project`.
- **`docs/security/data-protection.md`** — TLS/at-rest/isolation/lifecycle posture + the Track-B deferrals.

## Self-gating result
- **code-reviewer:** **NEEDS-WORK → resolved.** **BLOCKER B1**: `purge_project` filtered transformations by
  a non-existent `project_id` attribute, so transformations (and `activity_pct`) survived an erasure
  (orphaned provenance / incomplete erasure). **SHOULD-FIX S1**: document the `X-Forwarded-Proto` trust
  assumption. Both **fixed**. The reviewer confirmed everything else sound: export scoping (no leak), the
  owner-only/confirm/null-tenant guards, audit-last ordering, the cross-tenant sweep quality, the Track-B
  deferral honesty, and that the disclosed erasure-audit test correction matches the spec (not a weakening).
- **verifier (falsification):** **FALSIFIED → GATE HOLDS.** Round 1 FALSIFIED the incomplete erasure
  (transformations + activity_pct survived; the existing test had no progress coverage). **Fixed** — purge
  transformations by linkage to the removed observation/actual ids; clear only now-orphaned activity_pct
  codes (a code shared with another tenant is kept → no cross-tenant loss). Round 2 **GATE HOLDS**:
  exhaustive re-check confirmed complete acme erasure across **every** collection incl. the transformation +
  `activity_pct["A"]`, globex fully intact, activity_pct collision-safe, periods handled. HTTPS / export /
  erasure-authz / cross-tenant-sweep all held throughout.
- **Self-gating rule:** (dual PASS) ∧ (every threshold) ∧ (no weakened test) — **met**, after treating
  NEEDS-WORK/FALSIFIED as a non-pass and fixing the implementation. The fix is RED-proven (the new progress-
  erasure regression test fails against the pre-fix `purge_project`).

## Tests
9 D3 tests (HTTPS refuse/allow/default-off/probes-exempt; export tenant-scoped + role-gated; erasure
purges-only-that-tenant + **full progress-evidence purge** + confirm-token 409 + null-tenant blocked +
audited tombstone; cross-tenant isolation sweep over the live route table under strict mode). Full suite
green. One disclosed test correction (self-contradictory erasure-audit assertion → spec-aligned).

## Open / sequenced (Track-B deferrals, blocker-logged)
- **DB row-level-security** (a `tenant_id` RLS policy in Postgres beneath the app gate) and **enforced
  persisted retention** (scheduled auto-purge) + the SqlAlchemyStore `export_tenant`/`purge_tenant` land with
  durable persistence (Track B, before Phase E). The app-level gate + on-demand erasure are delivered now.
- **Next: D4** (scale/load — locust/k6 at 50–100k against the deployed stack; likely needs the deploy lane),
  then **D5** (SECURITY.md, post-launch, non-blocking) → Phase E.

**Gate: D3 (data protection & tenancy) — PASS.** The falsification did its job: it caught an incomplete
tenant erasure (surviving transformation provenance) that the happy-path tests missed — now complete,
collision-safe, and regression-locked.
