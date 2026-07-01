"""A6 — liveness/readiness probes for the deployed stack. /healthz is open (process up); /readyz
checks the store/DB is reachable (503 when not). RED until the endpoints exist.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from scheduling_platform import api

pytestmark = pytest.mark.contract

SECRET = "test-secret-key-at-least-32-bytes-long"


def test_healthz_is_open_and_ok():
    client = TestClient(api.create_app(jwt_secret=SECRET))
    r = client.get("/healthz")                                  # no auth — k8s liveness probe
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_readyz_ok_when_store_ready():
    client = TestClient(api.create_app(store=api.InMemoryStore(), jwt_secret=SECRET))
    r = client.get("/readyz")
    assert r.status_code == 200 and r.json()["status"] == "ready"


def test_readyz_503_when_store_not_ready():
    store = api.InMemoryStore()
    store.ready = lambda: False                                 # simulate the DB being unreachable
    client = TestClient(api.create_app(store=store, jwt_secret=SECRET))
    assert client.get("/readyz").status_code == 503
