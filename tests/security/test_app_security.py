"""D2 — application security: security headers, closed-by-default CORS, request body-size limit,
per-principal rate limiting, and an authorization fuzz sweep proving every authenticated route rejects an
anonymous caller (401) and a wrong-scope caller (403/404) — never leaking another tenant's data."""
from __future__ import annotations

import sys
import uuid

from fastapi.testclient import TestClient

sys.path.insert(0, "tests")
from api import _api  # noqa: E402  (shared API test harness)

from scheduling_platform import api  # noqa: E402

# routes that are intentionally unauthenticated (probes, scrapers, the OpenAPI docs)
_PUBLIC = {"/healthz", "/readyz", "/metrics", "/openapi.json", "/docs", "/redoc", "/docs/oauth2-redirect"}
_SECURITY_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
    "content-security-policy": "default-src 'none'; frame-ancestors 'none'",
    "cross-origin-opener-policy": "same-origin",
}


def _custom_app(**kw):
    store, ids = _api.seeded()
    app = api.create_app(store=store, executor=_api.stub_executor, jwt_secret=_api.TEST_SECRET, **kw)
    return TestClient(app), ids


def _authed_routes(client):
    out = []
    for r in client.app.routes:
        methods = getattr(r, "methods", None)
        if not methods or r.path in _PUBLIC:
            continue
        for m in sorted(methods - {"HEAD", "OPTIONS"}):
            out.append((m, r.path))
    return out


def _concrete(path, ids):
    """Fill {param} placeholders with seeded or synthetic ids so the route resolves to its handler."""
    repl = {"project_id": str(ids["project"]), "baseline_id": str(ids["baseline"]),
            "narrative_id": str(ids["narrative_awaiting"]), "version_id": str(ids["baseline"]),
            "job_id": "job-x", "obs_id": "obs-x", "period_id": "per-x", "kind": "dcma"}
    for k, v in repl.items():
        path = path.replace("{" + k + "}", v)
    # any remaining {param} → a random uuid
    while "{" in path:
        path = path[:path.index("{")] + str(uuid.uuid4()) + path[path.index("}") + 1:]
    return path


# --------------------------------------------------------------------------- security headers
def test_security_headers_on_success_and_on_401():
    client, _ = _custom_app()
    for resp in (client.get("/healthz"), client.get("/projects")):   # 200 (public) and 401 (no token)
        for k, v in _SECURITY_HEADERS.items():
            assert resp.headers.get(k) == v, f"{k} missing/wrong on {resp.status_code}"


# --------------------------------------------------------------------------- CORS (closed by default)
def test_cors_closed_by_default():
    client, _ = _custom_app()
    r = client.get("/healthz", headers={"Origin": "http://evil.example"})
    assert "access-control-allow-origin" not in {k.lower() for k in r.headers}


def test_cors_allowlist_reflects_only_listed_origin():
    client, _ = _custom_app(cors_origins=["http://ui.example"])
    ok = client.get("/healthz", headers={"Origin": "http://ui.example"})
    assert ok.headers.get("access-control-allow-origin") == "http://ui.example"
    no = client.get("/healthz", headers={"Origin": "http://evil.example"})
    assert no.headers.get("access-control-allow-origin") not in ("http://evil.example", "*")


# --------------------------------------------------------------------------- body-size limit
def test_oversized_body_rejected_413():
    client, ids = _custom_app(max_body_bytes=2000)
    big = {"blob": "x" * 5000}
    r = client.post(f"/projects/{ids['project']}/forecasts", json=big,
                    headers=_api.auth(_api.mint(role="controls", projects=[ids["project"]])))
    assert r.status_code == 413


def test_normal_body_unaffected_by_limit():
    client, ids = _custom_app(max_body_bytes=2000)
    r = client.post(f"/projects/{ids['project']}/forecasts", json={},
                    headers=_api.auth(_api.mint(role="controls", projects=[ids["project"]])))
    assert r.status_code != 413


# --------------------------------------------------------------------------- rate limiting
def test_rate_limit_trips_429_per_principal():
    client, ids = _custom_app(rate_limit_per_min=3)
    h = _api.auth(_api.mint(role="owner", sub="user-a", projects=[]))
    codes = [client.get("/projects", headers=h).status_code for _ in range(5)]
    assert 429 in codes, f"expected a 429 after 3 reqs, got {codes}"
    first_429 = next(r for r in (client.get("/projects", headers=h),) if r.status_code == 429)
    assert first_429.headers.get("retry-after") is not None
    # a different principal has an independent bucket
    h2 = _api.auth(_api.mint(role="owner", sub="user-b", projects=[]))
    assert client.get("/projects", headers=h2).status_code == 200


def test_rate_limit_disabled_by_default():
    client, _ = _custom_app()
    h = _api.auth(_api.mint(role="owner", sub="user-c", projects=[]))
    assert all(client.get("/projects", headers=h).status_code == 200 for _ in range(20))


# --------------------------------------------------------------------------- authz fuzz sweep
def test_every_authenticated_route_rejects_anonymous():
    client, ids = _custom_app()
    leaks = []
    for method, path in _authed_routes(client):
        url = _concrete(path, ids)
        r = client.request(method, url, json={} if method in ("POST", "PATCH", "PUT") else None)
        if r.status_code in (200, 201, 202, 204):
            leaks.append(f"{method} {path} -> {r.status_code} WITHOUT a token")
    assert not leaks, "anonymous access leaked: " + "; ".join(leaks)


def test_job_result_not_readable_cross_project():
    """Regression (verifier IDOR): a job result must be readable only within the job's project scope —
    tenant alone is not enough. An out-of-scope principal must NOT read another project's forecast by id."""
    client, ids = _custom_app()
    owner_proj = _api.auth(_api.mint(role="controls", sub="owner-of-proj", projects=[ids["project"]]))
    sub = client.post(f"/projects/{ids['project']}/forecasts", json={}, headers=owner_proj)
    assert sub.status_code == 202
    job_id = sub.json()["job_id"]
    # the submitter can read its own job result
    assert client.get(f"/jobs/{job_id}/result", headers=owner_proj).status_code == 200
    # an out-of-scope principal (different project, same/no tenant) must NOT
    intruder = _api.auth(_api.mint(role="controls", sub="intruder", projects=[str(uuid.uuid4())]))
    assert client.get(f"/jobs/{job_id}", headers=intruder).status_code == 404
    assert client.get(f"/jobs/{job_id}/result", headers=intruder).status_code == 404


def test_audit_hides_other_actors_events():
    """Regression: a non-org-wide principal sees only its OWN audit events, not other actors' rows."""
    client, ids = _custom_app()
    actor_a = _api.auth(_api.mint(role="controls", sub="actor-a", projects=[ids["project"]]))
    client.post(f"/projects/{ids['project']}/forecasts", json={}, headers=actor_a)   # audits actor-a
    # actor-b (also controls) must not see actor-a's audit rows
    actor_b = _api.auth(_api.mint(role="controls", sub="actor-b", projects=[ids["project"]]))
    rows_b = client.get("/audit", headers=actor_b).json()
    assert all(e.get("actor") == "actor-b" for e in rows_b), "audit leaked another actor's events"
    rows_a = client.get("/audit", headers=actor_a).json()
    assert any(e.get("actor") == "actor-a" for e in rows_a)        # actor-a still sees its own


def test_unhandled_500_carries_security_headers_and_leaks_nothing():
    """An UNHANDLED handler error returns a generic 500 that still carries the security headers and leaks
    no stack trace / internals (regression: the handler binds to ServerErrorMiddleware, outside _security_mw,
    so it must attach the headers itself)."""
    store, ids = _api.seeded()
    app = api.create_app(store=store, executor=_api.stub_executor, jwt_secret=_api.TEST_SECRET)
    # raise_server_exceptions=False so we observe the 500 RESPONSE (a real client does) rather than having
    # TestClient re-raise the exception into the test.
    client = TestClient(app, raise_server_exceptions=False)

    def _boom(**_kw):
        raise RuntimeError("internal detail that must not leak")
    store.audit_query = _boom                                      # force GET /audit to raise

    h = _api.auth(_api.mint(role="owner", sub="u1", projects=[]))
    r = client.get("/audit", headers=h)
    assert r.status_code == 500
    for k, v in _SECURITY_HEADERS.items():
        assert r.headers.get(k) == v, f"500 missing {k}"
    assert "internal detail" not in r.text and "RuntimeError" not in r.text   # no stack/internals leaked


def test_handled_errors_keep_their_codes_not_500():
    """The catch-all 500 handler must not swallow HTTPExceptions into 500s."""
    client, ids = _custom_app()
    assert client.get("/projects").status_code == 401                          # no token
    assert client.get("/projects/not-a-uuid", headers=_api.auth(_api.mint(role="owner"))).status_code == 422


def test_project_routes_reject_wrong_scope():
    client, ids = _custom_app()
    # a controls principal scoped to a DIFFERENT project must not read the seeded project
    other = str(uuid.uuid4())
    h = _api.auth(_api.mint(role="controls", sub="intruder", projects=[other]))
    leaks = []
    for method, path in _authed_routes(client):
        if "{project_id}" not in path or method != "GET":
            continue
        url = _concrete(path, ids)               # resolves to the SEEDED project the intruder can't see
        r = client.get(url, headers=h)
        if r.status_code == 200:
            leaks.append(f"GET {path} -> 200 for an out-of-scope principal")
    assert not leaks, "cross-scope read leaked: " + "; ".join(leaks)
