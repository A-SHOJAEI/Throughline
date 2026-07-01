"""GREEN-phase coverage (disclosed): exercise the resource/job endpoints the contract suite reaches
only indirectly — narrative reads, the scenario job, a draft-version update (the non-approved PATCH
branch), and job 404s. Pins no new guarantee; closes the remaining endpoint branches.
"""
from __future__ import annotations

import uuid

import pytest

from _api import make_authed

pytestmark = pytest.mark.contract


def test_get_narrative_and_list_narratives():
    client, ids, h = make_authed()
    one = client.get(f"/narratives/{ids['narrative_awaiting']}", headers=h)
    assert one.status_code == 200
    body = one.json()
    assert body["method"].startswith("AACE")
    assert body["sections"] and body["claims"]

    listing = client.get(f"/projects/{ids['project']}/narratives", headers=h)
    assert listing.status_code == 200
    assert len(listing.json()) == 2     # awaiting + rejected


def test_scenario_job_handle():
    client, ids, h = make_authed()
    r = client.post(f"/projects/{ids['project']}/scenarios", headers=h, json={"objective": "makespan"})
    assert r.status_code == 202
    state = client.get(r.json()["status_url"], headers=h).json()
    assert state["status"] == "succeeded"
    result = client.get(state["result_url"], headers=h).json()
    assert result["provenance"]["engine"] == "rcpsp"


def test_patch_draft_version_succeeds():
    client, ids, h = make_authed()
    r = client.patch(f"/versions/{ids['baseline_draft']}", headers=h,
                     json={"snapshot": {"activities": [{"code": "A", "dur": 6}]}})
    assert r.status_code == 200
    assert r.json()["status"] == "draft"


def test_unknown_job_and_result_are_404():
    client, _ids, h = make_authed()
    assert client.get(f"/jobs/{uuid.uuid4()}", headers=h).status_code == 404
    assert client.get(f"/jobs/{uuid.uuid4()}/result", headers=h).status_code == 404
