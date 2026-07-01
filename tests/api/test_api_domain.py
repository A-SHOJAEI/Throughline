"""Contract (domain guarantees at the boundary — headline): no endpoint mutates an approved baseline
(ADR 0001); the narrative finalize endpoint requires an authorized approver and refuses a
rejected/unvalidated run (ADR 0005/0009); every auto-derived value carries provenance. RED until api.
"""
from __future__ import annotations

import pytest

from _api import auth, make_app, make_authed, mint

pytestmark = pytest.mark.contract


def test_cannot_mutate_an_approved_baseline():
    client, ids, h = make_authed()
    r = client.patch(f"/versions/{ids['baseline']}", headers=h, json={"snapshot": {"activities": []}})
    assert r.status_code == 409   # approved baseline is immutable; re-baselining is a separate action


def test_narrative_finalize_for_authorized_approver():
    client, ids, h = make_authed()   # controls = an authorized approver
    r = client.post(f"/narratives/{ids['narrative_awaiting']}/approve", headers=h, json={})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "finalized"
    assert body["approver"]


def test_cannot_finalize_a_rejected_run():
    client, ids, h = make_authed()
    r = client.post(f"/narratives/{ids['narrative_rejected']}/approve", headers=h, json={})
    assert r.status_code == 409   # a rejected/unvalidated narrative can never be finalized


def test_finalize_requires_an_authorized_role():
    client, ids = make_app()
    token = mint(role="scheduler", projects=[ids["project"]])   # scheduler is not an approver
    r = client.post(f"/narratives/{ids['narrative_awaiting']}/approve", headers=auth(token), json={})
    assert r.status_code == 403


def test_auto_derived_values_carry_provenance():
    client, ids, h = make_authed()
    health = client.get(f"/projects/{ids['project']}/health", headers=h)
    assert health.status_code == 200
    assert "provenance" in health.json()

    sub = client.post(f"/projects/{ids['project']}/forecasts", headers=h, json={}).json()
    state = client.get(sub["status_url"], headers=h).json()
    assert state["status"] == "succeeded"
    result = client.get(state["result_url"], headers=h).json()
    assert result["provenance"]["engine"] == "sra"
