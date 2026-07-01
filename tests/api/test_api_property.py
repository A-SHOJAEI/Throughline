"""Property (Hypothesis): job submission is idempotent under an Idempotency-Key; job ids are unique;
polling a finished job returns a stable result. RED until scheduling_platform.api exists.
"""
from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from _api import make_authed

pytestmark = pytest.mark.property


def test_distinct_submits_get_unique_job_ids():
    client, ids, h = make_authed()
    j1 = client.post(f"/projects/{ids['project']}/forecasts", headers=h, json={}).json()["job_id"]
    j2 = client.post(f"/projects/{ids['project']}/forecasts", headers=h, json={}).json()["job_id"]
    assert j1 != j2


@settings(max_examples=25, deadline=None)
@given(key=st.text(alphabet="abcdef0123456789-", min_size=4, max_size=20))
def test_idempotent_submit_returns_the_same_job(key):
    client, ids, h = make_authed()
    headers = {"Idempotency-Key": key, **h}
    body = {"project_id": str(ids["project"]), "source": "schedule.xer"}
    j1 = client.post("/imports", headers=headers, json=body)
    j2 = client.post("/imports", headers=headers, json=body)
    assert j1.status_code == 202 and j2.status_code == 202
    assert j1.json()["job_id"] == j2.json()["job_id"]   # same key -> same job, no duplicate work


def test_polling_a_finished_job_is_stable():
    client, ids, h = make_authed()
    sub = client.post(f"/projects/{ids['project']}/forecasts", headers=h, json={}).json()
    first = client.get(sub["status_url"], headers=h).json()
    second = client.get(sub["status_url"], headers=h).json()
    assert first == second
