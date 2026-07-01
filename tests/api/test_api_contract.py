"""Contract (endpoints): request/response schemas + status codes, the 202 job-handle -> poll -> result
pattern, and an auto-generated OpenAPI 3.1 schema. RED until scheduling_platform.api exists.
"""
from __future__ import annotations

import pytest

from _api import make_authed

pytestmark = pytest.mark.contract


def test_openapi_schema_is_3_1():
    client, _ids, _h = make_authed()
    r = client.get("/openapi.json")
    assert r.status_code == 200
    assert r.json()["openapi"].startswith("3.1")


def test_list_and_read_project():
    client, ids, h = make_authed()
    r = client.get("/projects", headers=h)
    assert r.status_code == 200
    assert any(p["id"] == str(ids["project"]) for p in r.json())

    r = client.get(f"/projects/{ids['project']}", headers=h)
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == str(ids["project"])
    assert body["name"] == "Tower A"


def test_read_activities():
    client, ids, h = make_authed()
    r = client.get(f"/projects/{ids['project']}/activities", headers=h)
    assert r.status_code == 200
    codes = {a["source_code"] for a in r.json()}
    assert codes == {"A", "B"}


def test_unknown_project_is_404():
    client, _ids, h = make_authed()
    import uuid
    r = client.get(f"/projects/{uuid.uuid4()}", headers=h)
    assert r.status_code == 404


def test_job_handle_pattern_forecast():
    client, ids, h = make_authed()
    r = client.post(f"/projects/{ids['project']}/forecasts", headers=h, json={"iterations": 1000})
    assert r.status_code == 202
    handle = r.json()
    assert "job_id" in handle and "status_url" in handle

    poll = client.get(handle["status_url"], headers=h)
    assert poll.status_code == 200
    state = poll.json()
    assert state["status"] in ("queued", "running", "succeeded")
    # the stub executor finishes deterministically; once succeeded, a result_url resolves
    if state["status"] == "succeeded":
        result = client.get(state["result_url"], headers=h)
        assert result.status_code == 200
        assert "p50_days" in result.json()
