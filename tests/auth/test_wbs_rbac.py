"""Hardening — A4c WBS-branch RBAC: a principal scoped to a WBS branch reads only that branch's activities
(subtree-inclusive), applied after tenant + project access. Empty scope = unrestricted (no regression).

RED until Principal.wbs_scope + _wbs_visible_codes + the filtered reads exist.
"""
from __future__ import annotations

import datetime as dt
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

from scheduling_platform import api
from scheduling_platform import models as M
from scheduling_platform.models.enums import RelationshipType as RT

pytestmark = pytest.mark.contract

EPOCH = dt.date(2026, 6, 1)
SECRET = "test-secret-key-at-least-32-bytes-long"


def _project():
    p = M.Project(id=uuid.uuid4(), name="WBS", data_date=EPOCH, status="active", tenant_id="acme")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=[True] * 7, exceptions=[])
    root = M.WBSNode(id=uuid.uuid4(), project=p, code="1", name="Project")
    n11 = M.WBSNode(id=uuid.uuid4(), project=p, code="1.1", name="Structure", parent_id=root.id)
    n12 = M.WBSNode(id=uuid.uuid4(), project=p, code="1.2", name="MEP", parent_id=root.id)
    n111 = M.WBSNode(id=uuid.uuid4(), project=p, code="1.1.1", name="Foundations", parent_id=n11.id)
    a = M.Activity(id=uuid.uuid4(), project=p, source_code="A", name="A", duration_days=5, calendar=cal, wbs=n11)
    b = M.Activity(id=uuid.uuid4(), project=p, source_code="B", name="B", duration_days=5, calendar=cal, wbs=n111)
    c = M.Activity(id=uuid.uuid4(), project=p, source_code="C", name="C", duration_days=5, calendar=cal, wbs=n12)
    M.Activity(id=uuid.uuid4(), project=p, source_code="D", name="D", duration_days=5, calendar=cal)  # no WBS
    M.Relationship(id=uuid.uuid4(), project=p, predecessor=a, successor=b, type=RT.FS, lag_days=0, calendar=cal)
    M.Relationship(id=uuid.uuid4(), project=p, predecessor=b, successor=c, type=RT.FS, lag_days=0, calendar=cal)
    return p


def _token(*, wbs_scope=None, role="owner", tenant="acme"):
    claims = {"sub": "u", "role": role, "tenant": tenant, "projects": []}
    if wbs_scope is not None:
        claims["wbs_scope"] = wbs_scope
    return jwt.encode(claims, SECRET, algorithm="HS256")


def _client():
    store = api.InMemoryStore()
    p = _project()
    store.add_project(p)
    return TestClient(api.create_app(store=store, jwt_secret=SECRET)), p


def _codes(rows):
    return {r["source_code"] for r in rows}


# --------------------------------------------------------------------------- branch scoping
def test_branch_scope_sees_only_its_subtree():
    client, p = _client()
    h = {"Authorization": f"Bearer {_token(wbs_scope=['1.1'])}"}
    acts = client.get(f"/projects/{p.id}/activities", headers=h).json()
    assert {a["source_code"] for a in acts} == {"A", "B"}      # 1.1 + descendant 1.1.1; not C (1.2) nor D


def test_root_scope_sees_all_assigned_not_unassigned():
    client, p = _client()
    h = {"Authorization": f"Bearer {_token(wbs_scope=['1'])}"}
    acts = client.get(f"/projects/{p.id}/activities", headers=h).json()
    assert {a["source_code"] for a in acts} == {"A", "B", "C"}  # all assigned; D (no WBS) excluded


def test_no_scope_is_unrestricted():
    client, p = _client()
    h = {"Authorization": f"Bearer {_token()}"}                 # no wbs_scope claim
    acts = client.get(f"/projects/{p.id}/activities", headers=h).json()
    assert {a["source_code"] for a in acts} == {"A", "B", "C", "D"}


def test_unknown_scope_is_fail_closed():
    client, p = _client()
    h = {"Authorization": f"Bearer {_token(wbs_scope=['9.9'])}"}
    acts = client.get(f"/projects/{p.id}/activities", headers=h).json()
    assert acts == []                                           # matches nothing → shows nothing


# --------------------------------------------------------------------------- cpm + relationships
def test_cpm_is_filtered_but_math_is_whole_network():
    client, p = _client()
    full = client.get(f"/projects/{p.id}/cpm",
                      headers={"Authorization": f"Bearer {_token()}"}).json()
    scoped = client.get(f"/projects/{p.id}/cpm",
                        headers={"Authorization": f"Bearer {_token(wbs_scope=['1.1'])}"}).json()
    assert _codes(scoped["activities"]) == {"A", "B"}
    # the branch view does not recompute in isolation: A/B float matches the full-network CPM
    full_tf = {a["source_code"]: a["total_float"] for a in full["activities"]}
    for a in scoped["activities"]:
        assert a["total_float"] == full_tf[a["source_code"]]


def test_relationships_filtered_to_in_scope_endpoints():
    client, p = _client()
    h = {"Authorization": f"Bearer {_token(wbs_scope=['1.1'])}"}
    rels = client.get(f"/projects/{p.id}/relationships", headers=h).json()
    pairs = {(r["predecessor"], r["successor"]) for r in rels}
    assert ("A", "B") in pairs and ("B", "C") not in pairs      # B->C crosses out of 1.1


def test_flowline_filtered_to_branch():
    client, p = _client()
    h = {"Authorization": f"Bearer {_token(wbs_scope=['1.1'])}"}
    body = client.get(f"/projects/{p.id}/flowline", headers=h).json()
    assert {f["id"] for f in body["flowlines"]} == {"A", "B"}   # per-activity → must be branch-filtered


def test_non_list_wbs_scope_claim_is_safe():
    # a malformed string claim must NOT explode into per-character codes (which would match nothing or leak)
    client, p = _client()
    h = {"Authorization": f"Bearer {_token(wbs_scope='1.1')}"}   # string, not a list
    acts = client.get(f"/projects/{p.id}/activities", headers=h).json()
    assert {a["source_code"] for a in acts} == {"A", "B"}        # treated as the single code "1.1"


# --------------------------------------------------------------------------- helper unit
def test_wbs_visible_codes_terminates_on_cycle():
    p = M.Project(id=uuid.uuid4(), name="cyc", data_date=EPOCH, status="active")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=[True] * 7, exceptions=[])
    x = M.WBSNode(id=uuid.uuid4(), project=p, code="X", name="X")
    y = M.WBSNode(id=uuid.uuid4(), project=p, code="Y", name="Y", parent_id=x.id)
    x.parent_id = y.id                                           # 2-node parent cycle
    M.Activity(id=uuid.uuid4(), project=p, source_code="ax", name="ax", duration_days=1, calendar=cal, wbs=x)
    M.Activity(id=uuid.uuid4(), project=p, source_code="ay", name="ay", duration_days=1, calendar=cal, wbs=y)
    pr = api.Principal(sub="u", role="owner", wbs_scope=frozenset({"X"}))
    assert api._wbs_visible_codes(p, pr) == {"ax", "ay"}         # terminates, subtree-correct


def test_wbs_visible_codes_none_when_unscoped():
    _, p = _client()
    assert api._wbs_visible_codes(p, api.Principal(sub="u", role="owner")) is None
    assert api._wbs_visible_codes(p, api.Principal(sub="u", role="owner",
                                                   wbs_scope=frozenset({"1.1"}))) == {"A", "B"}
