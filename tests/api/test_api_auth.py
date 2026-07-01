"""Auth / RBAC: OIDC bearer required; role + project scoping; unauthorized -> 403. RED until api.
"""
from __future__ import annotations

import uuid

import pytest

from _api import auth, make_app, mint

pytestmark = pytest.mark.contract


def test_missing_bearer_token_is_401():
    client, ids = make_app()
    assert client.get(f"/projects/{ids['project']}").status_code == 401


def test_invalid_bearer_token_is_401():
    client, ids = make_app()
    r = client.get(f"/projects/{ids['project']}", headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401


def test_out_of_scope_project_is_403():
    client, ids = make_app()
    token = mint(role="controls", projects=[uuid.uuid4()])   # scoped to a different project
    r = client.get(f"/projects/{ids['project']}", headers=auth(token))
    assert r.status_code == 403


def test_in_scope_request_is_authorized():
    client, ids = make_app()
    token = mint(role="scheduler", projects=[ids["project"]])
    assert client.get(f"/projects/{ids['project']}", headers=auth(token)).status_code == 200


def test_owner_role_has_org_wide_read():
    client, ids = make_app()
    token = mint(role="owner", projects=[])   # no explicit project scope
    assert client.get(f"/projects/{ids['project']}", headers=auth(token)).status_code == 200
