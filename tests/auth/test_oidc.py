"""A4a — OIDC/JWKS token verification. RS256 verified against a JWKS (rotating keys) with issuer/
audience checks; expired + forged + unknown-kid tokens rejected. Offline: a generated RSA keypair + a
JWKS dict (no IdP). RED until scheduling_platform.auth exists.
"""
from __future__ import annotations

import datetime as dt
import json
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from scheduling_platform import api, auth
from scheduling_platform import models as M

pytestmark = pytest.mark.contract

ISS = "https://idp.example/realms/throughline"
AUD = "throughline-api"


def _key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _jwk(priv, kid):
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(priv.public_key()))
    jwk.update(kid=kid, use="sig", alg="RS256")
    return jwk


def _jwks(*pairs):
    return {"keys": [_jwk(priv, kid) for priv, kid in pairs]}


def _mint(priv, kid, *, iss=ISS, aud=AUD, exp_delta=3600, **claims):
    now = dt.datetime.now(dt.timezone.utc)               # real now so a valid token isn't pre-expired
    payload = {"sub": "u1", "role": "controls", "iss": iss, "aud": aud, "iat": now}
    if exp_delta is not None:
        payload["exp"] = now + dt.timedelta(seconds=exp_delta)
    payload.update(claims)
    return jwt.encode(payload, priv, algorithm="RS256", headers={"kid": kid})


def test_valid_rs256_token_verifies():
    k = _key()
    verify = auth.make_oidc_verifier(jwks=_jwks((k, "k1")), issuer=ISS, audience=AUD)
    claims = verify(_mint(k, "k1", role="owner"))
    assert claims["sub"] == "u1" and claims["role"] == "owner"


def test_key_rotation_resolves_by_kid():
    k1, k2 = _key(), _key()
    verify = auth.make_oidc_verifier(jwks=_jwks((k1, "k1"), (k2, "k2")), issuer=ISS, audience=AUD)
    assert verify(_mint(k1, "k1"))["sub"] == "u1"      # both keys in the set verify
    assert verify(_mint(k2, "k2"))["sub"] == "u1"


def test_forged_token_signed_by_foreign_key_is_rejected():
    k, attacker = _key(), _key()
    verify = auth.make_oidc_verifier(jwks=_jwks((k, "k1")), issuer=ISS, audience=AUD)
    forged = _mint(attacker, "k1")                      # claims kid k1 but signed by a foreign key
    with pytest.raises(auth.AuthError):
        verify(forged)


def test_unknown_kid_is_rejected():
    k = _key()
    verify = auth.make_oidc_verifier(jwks=_jwks((k, "k1")), issuer=ISS, audience=AUD)
    with pytest.raises(auth.AuthError):
        verify(_mint(k, "k999"))                        # kid not in the JWKS


def test_expired_and_missing_exp_are_rejected():
    k = _key()
    verify = auth.make_oidc_verifier(jwks=_jwks((k, "k1")), issuer=ISS, audience=AUD)
    with pytest.raises(auth.AuthError):
        verify(_mint(k, "k1", exp_delta=-60))           # expired
    with pytest.raises(auth.AuthError):
        verify(_mint(k, "k1", exp_delta=None))          # exp required


def test_wrong_issuer_and_audience_are_rejected():
    k = _key()
    verify = auth.make_oidc_verifier(jwks=_jwks((k, "k1")), issuer=ISS, audience=AUD)
    with pytest.raises(auth.AuthError):
        verify(_mint(k, "k1", iss="https://evil.example"))
    with pytest.raises(auth.AuthError):
        verify(_mint(k, "k1", aud="some-other-api"))


def test_hs256_dev_verifier_round_trips_and_rejects_garbage():
    secret = "dev-secret-at-least-32-bytes-long-xx"
    verify = auth.make_hs256_verifier(secret)
    assert verify(jwt.encode({"sub": "u1"}, secret, algorithm="HS256"))["sub"] == "u1"
    with pytest.raises(auth.AuthError):
        verify("not-a-valid-token")


def test_malformed_token_header_is_rejected():
    k = _key()
    verify = auth.make_oidc_verifier(jwks=_jwks((k, "k1")), issuer=ISS, audience=AUD)
    with pytest.raises(auth.AuthError):
        verify("not.a.jwt")


def test_jwks_url_source_resolves_via_pyjwkclient(monkeypatch):
    k = _key()

    class _FakeSigningKey:
        key = k.public_key()

    class _FakeClient:
        def __init__(self, url):
            pass

        def get_signing_key_from_jwt(self, token):
            return _FakeSigningKey()

    monkeypatch.setattr(auth.jwt, "PyJWKClient", _FakeClient)
    verify = auth.make_oidc_verifier(jwks="https://idp.example/realms/tl/jwks", issuer=ISS, audience=AUD)
    assert verify(_mint(k, "k1"))["sub"] == "u1"


def test_default_app_refuses_well_known_change_me_secret():
    # Fail closed: an app built with no verifier + the default secret must NOT accept a token forged
    # with the well-known "change-me" secret (it uses a random per-process secret instead).
    import warnings

    store = api.InMemoryStore()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        app = api.create_app(store=store)        # verifier=None, jwt_secret default "change-me"
    client = TestClient(app)
    forged = {"Authorization": f"Bearer {jwt.encode({'sub': 'x', 'role': 'owner'}, 'change-me', algorithm='HS256')}"}
    assert client.get("/projects", headers=forged).status_code == 401


def test_api_accepts_valid_rs256_and_rejects_expired_or_forged():
    k, attacker = _key(), _key()
    store = api.InMemoryStore()
    p = M.Project(id=uuid.uuid4(), name="P", data_date=dt.date(2026, 6, 1), status="active")
    store.add_project(p)
    app = api.create_app(store=store, verifier=auth.make_oidc_verifier(jwks=_jwks((k, "k1")), issuer=ISS, audience=AUD))
    client = TestClient(app)

    ok = {"Authorization": f"Bearer {_mint(k, 'k1', role='owner')}"}
    assert client.get("/projects", headers=ok).status_code == 200
    expired = {"Authorization": f"Bearer {_mint(k, 'k1', role='owner', exp_delta=-60)}"}
    assert client.get("/projects", headers=expired).status_code == 401
    forged = {"Authorization": f"Bearer {_mint(attacker, 'k1', role='owner')}"}
    assert client.get("/projects", headers=forged).status_code == 401
