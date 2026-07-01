# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""OIDC / JWKS token verification (Phase A4a).

Replaces the HS256 shared-secret check with RS256 verified against a configurable IdP's JWKS (key
rotation by `kid`), plus issuer/audience checks; expired and forged tokens are rejected. A dev HS256
verifier is kept so offline CI needs no IdP. The verifier is injected into the app; the Keycloak IdP
*service* is provisioned in A6.
"""
from __future__ import annotations

import jwt


class AuthError(Exception):
    """Raised when a bearer token fails verification (bad signature, expired, wrong iss/aud, unknown kid)."""


def make_hs256_verifier(secret):
    """Dev/offline verifier: symmetric HS256 (keeps CI deterministic, no IdP needed)."""

    def verify(token):
        try:
            return jwt.decode(token, secret, algorithms=["HS256"])
        except jwt.PyJWTError as exc:
            raise AuthError(str(exc)) from exc

    return verify


def make_oidc_verifier(*, jwks, issuer=None, audience=None, algorithms=("RS256",), leeway=0):
    """Production verifier: resolve the signing key by the token's `kid` from `jwks` (a JWKS dict for
    tests, or a JWKS URL via PyJWKClient), then verify signature + required `exp` + optional iss/aud.

    Raises AuthError on any failure."""
    if isinstance(jwks, str):
        client = jwt.PyJWKClient(jwks)

        def _key(token):
            try:
                return client.get_signing_key_from_jwt(token).key
            except Exception as exc:   # incl. transport/JWKS errors → 401, never a 500 stack leak
                raise AuthError(f"could not resolve signing key: {exc}") from exc
    else:
        keyset = jwt.PyJWKSet.from_dict(jwks)
        keys = {k.key_id: k.key for k in keyset.keys if k.key_id}   # skip keyless JWKs (no kid-None match)

        def _key(token):
            try:
                kid = jwt.get_unverified_header(token).get("kid")
            except jwt.PyJWTError as exc:
                raise AuthError(f"malformed token header: {exc}") from exc
            if kid not in keys:
                raise AuthError(f"unknown key id {kid!r}")
            return keys[kid]

    options = {"require": ["exp"], "verify_aud": audience is not None}

    def verify(token):
        key = _key(token)
        try:
            return jwt.decode(token, key, algorithms=list(algorithms), issuer=issuer,
                              audience=audience, options=options, leeway=leeway)
        except jwt.PyJWTError as exc:
            raise AuthError(str(exc)) from exc

    return verify
