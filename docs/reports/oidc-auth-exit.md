# A4a Exit Report — OIDC / JWKS Token Verification

Phase A, component A4a (the security-critical half of A4; runbook §3). The HS256 shared-secret check is
replaced by real **OIDC**: RS256 bearer tokens verified against a configurable IdP's **JWKS** (key
rotation by `kid`), with issuer/audience checks; expired and forged tokens rejected. Strict TDD; dual
self-review (one reviewer tasked with forging a token). **Tenant isolation + WBS-branch RBAC are A4b;**
the Keycloak IdP *service* is provisioned in **A6**.

## What changed
- `auth.py`: `make_oidc_verifier(*, jwks, issuer, audience, algorithms=("RS256",), leeway)` — resolves the
  signing key by `kid` (JWKS dict for tests, or URL via `PyJWKClient`), verifies signature + **required
  `exp`** + optional iss/aud; `AuthError` on any failure. `make_hs256_verifier(secret)` is the dev/offline
  verifier. Keyless JWKs are skipped (no kid-None match); URL/transport errors → `AuthError` (401, no 500).
- `api.py`: `create_app(verifier=...)` injects it; `_get_principal` verifies via `app.state.verifier` →
  401 on `AuthError`. **Fail-closed default:** the well-known `"change-me"` secret is replaced by a random
  per-process secret (a misconfigured deploy authenticates nobody, never accepts a forged owner token).
  The served `app` is env-driven (`_app_from_env`): OIDC via `TL_OIDC_JWKS_URL`, else HS256 from
  `TL_JWT_SECRET`, else the random-secret dev fallback.

## Acceptance numbers (real, measured offline)
| Gate | Result |
|---|---|
| **alg:none bypass** | refused (`alg` not in the RS256 allow-list) — verifier confirmed by hand-crafted token. |
| **RS256→HS256 key confusion** | refused — public-key-as-HMAC-secret tokens (PEM/DER/PKCS1, with a valid kid) all rejected because `algorithms` is pinned to RS256. |
| **forged / unknown-kid** | foreign-key signature and absent kid both → `AuthError`. |
| **expired / missing-exp** | rejected (`exp` required). |
| **wrong iss / aud** | rejected; `audience=None` safely skips only aud, still verifies signature + iss. |
| **key rotation** | a 2-key JWKS verifies a token signed by either, resolved by kid. |
| **fail-closed default** | a `"change-me"`-forged owner token → **401** (random per-process secret). |
| **API surface** | valid RS256 owner → 200; expired/forged/alg:none → **401**, never 500. |
| **Coverage** | `auth.py` **95%** (≥90%). |
| **Back-compat** | full functional suite **357 passed, 1 skipped**; existing API tests green on explicit secrets. |

## Self-gating result
- **code-reviewer:** initial **PASS** with a SHOULD-FIX (the `change-me` fail-open footgun). Fixed
  (random-secret fallback + env-driven app + JWKS-edge hardening); re-review **PASS** ("prior SHOULD-FIX
  CLEARED; the random fallback is genuine").
- **verifier (falsification):** **GATE HOLDS** — could not forge or bypass: independently confirmed
  alg:none and RS256→HS256 confusion are blocked, exp/iss/aud enforced, kid tricks → clean 401, no 500
  leak on the served path. 95% coverage; no weakened test (clean TDD history).
- **Self-gating rule:** (dual PASS) ∧ (thresholds met) ∧ (no weakened test) — **met.**

## Open / sequenced (honest)
- **A4b — tenant isolation + RBAC**: a `tenant_id` on the Principal + domain entities (migration),
  cross-tenant access impossible across every endpoint (parametrized), WBS-branch scoping, and the two
  deferred items (import tenant stamp, job-result access).
- **A6** provisions the Keycloak IdP compose service the OIDC verifier points at.
- URL-mode happy path is covered; the IdP-outage branch (lines 40-41) maps to 401 but is exercised only
  in production transport (a one-line fake-raising-client test could close it — non-blocking).
- A non-default but weak `TL_JWT_SECRET` is trusted by design (the HS256 dev escape hatch).

**Gate: A4a (OIDC/JWKS verification) — PASS.**
