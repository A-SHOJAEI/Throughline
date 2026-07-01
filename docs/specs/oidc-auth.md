# Component: OIDC / JWKS Token Verification (Phase A4a)

## Purpose
Replace the HS256 shared-secret token check with real **OIDC**: verify RS256 bearer tokens against a
configurable IdP's **JWKS** (supporting key rotation by `kid`), with issuer/audience checks, rejecting
expired and forged tokens. This is the security-critical half of A4; tenant isolation + RBAC branch
scoping are A4b. The Keycloak IdP *service* is provisioned in A6 (compose); A4a delivers the verifier the
served app uses and is testable offline against a generated JWKS.

## Locked decisions that apply
ADR 0005 (the boundary enforces guarantees), the API spec (OIDC bearer auth). No conflict — this hardens
the existing bearer seam.

## Behavior / interface (`scheduling_platform.auth`)
- `make_oidc_verifier(*, jwks, issuer=None, audience=None, algorithms=("RS256",), leeway=0) -> (token)->claims`
  — resolves the signing key by the token's `kid` from `jwks` (a JWKS **dict** for tests, or a JWKS **URL**
  via `PyJWKClient` in production), verifies signature + `exp` (required) + optional `iss`/`aud`. Raises
  `AuthError` on any failure (unknown kid, bad signature, expired, wrong issuer/audience, missing exp).
- `make_hs256_verifier(secret)` — the dev/offline verifier (keeps CI deterministic, no IdP needed).
- `create_app(..., verifier=None)` injects the verifier; default = `make_hs256_verifier(jwt_secret)` so the
  whole existing suite is unchanged. `_get_principal` calls `app.state.verifier(token)` → claims → Principal;
  any verification error → **401**.

## Tests to write FIRST (offline — generated RSA keypair + JWKS, no IdP)
- **valid RS256** token signed by a JWKS key verifies → claims returned.
- **key rotation:** a JWKS with two keys verifies a token signed by *either* (resolved by `kid`).
- **forged** (signed by a key not in the JWKS, or tampered payload) → `AuthError`.
- **unknown kid** (token `kid` absent from the JWKS) → `AuthError`.
- **expired** (`exp` in the past) → `AuthError`; **missing exp** → `AuthError` (exp required).
- **wrong issuer / wrong audience** → `AuthError`.
- **API integration:** `create_app(verifier=make_oidc_verifier(...))` → a valid RS256 owner token gets
  200 on a read endpoint; an expired/forged token gets **401** across the surface.
- **back-compat:** the default HS256 verifier leaves every existing API test green.

## Definition of done
RS256/JWKS verification with rotation + issuer/audience + expired/forged rejection, injected into the
served app; the existing suite is green on the HS256 default; coverage ≥90% on `auth.py`. (Keycloak
compose service → A6; tenant isolation + WBS-branch RBAC → A4b.)
