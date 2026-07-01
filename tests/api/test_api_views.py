"""Portfolio rollup + LBMS flowline + baseline-vs-current compare (controls/UI deepening).
docs/specs/portfolio-and-views.md; ADR 0001 (compare reads baseline, never mutates) / 0002 (portfolio
is a projection over immutable snapshots, not a live solver query). RED until the endpoints exist.
"""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from _api import TEST_SECRET, api, auth, make_app, make_authed, make_owner, mint, seeded, stub_executor

pytestmark = pytest.mark.contract


def test_portfolio_scopes_to_the_principals_projects():
    client, ids = make_app()
    h = auth(mint(role="scheduler", projects=[ids["project"]]))   # NOT org-wide
    b = client.get("/portfolio", headers=h).json()
    assert b["project_count"] == 1                                 # only the in-scope project, not all
    assert b["projects"][0]["project_id"] == str(ids["project"])


def test_single_location_flowline_does_not_fabricate_travel():
    store, ids = seeded()
    store.set_locations(ids["project"], ["L1"])                    # a single zone
    client = TestClient(api.create_app(store=store, executor=stub_executor, jwt_secret=TEST_SECRET))
    h = auth(mint(role="controls", projects=[ids["project"]]))
    fl = client.get(f"/projects/{ids['project']}/flowline", headers=h).json()["flowlines"][0]
    # one zone → a flat line, no vertical travel to a phantom second zone, zero production rate
    assert fl["points"][0][1] == 0 and fl["points"][-1][1] == 0
    assert fl["production_rate"] == 0


# ---- portfolio ------------------------------------------------------------------
def test_portfolio_reconciles_to_per_project_truth():
    client, _ids, h = make_owner()
    r = client.get("/portfolio", headers=h)
    assert r.status_code == 200
    b = r.json()
    assert b["project_count"] == len(b["projects"])
    assert b["total_delay_exposure_wd"] == sum(p["delay_exposure_wd"] for p in b["projects"])
    assert all(0 <= p["milestone_confidence"] <= 1 for p in b["projects"])   # maps to SRA P-bands
    assert b["provenance"]["source"] == "snapshot-projection"                # no live solver


def test_portfolio_requires_authentication():
    client, _ids = make_app()
    assert client.get("/portfolio").status_code == 401


# ---- flowline -------------------------------------------------------------------
def test_flowline_slope_equals_production_rate():
    client, ids, h = make_authed()
    r = client.get(f"/projects/{ids['project']}/flowline", headers=h)
    assert r.status_code == 200
    b = r.json()
    assert b["locations"]
    fl = b["flowlines"][0]
    (t0, l0), (t1, l1) = fl["points"][0], fl["points"][-1]
    assert (l1 - l0) / (t1 - t0) == pytest.approx(fl["production_rate"])      # slope == production rate
    assert fl["points"][0][0] >= 0                                            # zone↔time: starts at ES offset


def test_flowline_unknown_project_is_404():
    client, _ids, h = make_authed()
    assert client.get(f"/projects/{uuid.uuid4()}/flowline", headers=h).status_code == 404


def test_flowline_zero_duration_milestone_keeps_slope_equal_to_production_rate():
    # A zero-duration milestone occupies no time on the chart. It must NOT be drawn as instant
    # ("vertical") travel across every zone with a finite production rate the slope contradicts —
    # the slope == production-rate guarantee must hold for EVERY line (review finding B1).
    import datetime as _dt

    from scheduling_platform import models as M
    from scheduling_platform.models.enums import RelationshipType

    p = M.Project(id=uuid.uuid4(), name="MS", data_date=_dt.date(2026, 6, 1), status="active")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="c", workweek_mask=[True] * 7, exceptions=[])
    a = M.Activity(id=uuid.uuid4(), project=p, source_code="A", name="Excavate", duration_days=5, calendar=cal)
    ms = M.Activity(id=uuid.uuid4(), project=p, source_code="M", name="Milestone", duration_days=0, calendar=cal)
    M.Relationship(id=uuid.uuid4(), project=p, predecessor=a, successor=ms,
                   type=RelationshipType.FS, lag_days=0, calendar=cal)
    store = api.InMemoryStore()
    store.add_project(p)
    store.set_locations(p.id, ["L1", "L2", "L3"])
    client = TestClient(api.create_app(store=store, executor=stub_executor, jwt_secret=TEST_SECRET))
    h = auth(mint(role="controls", projects=[p.id]))
    b = client.get(f"/projects/{p.id}/flowline", headers=h).json()
    for fl in b["flowlines"]:
        (t0, l0), (t1, l1) = fl["points"][0], fl["points"][-1]
        if t1 == t0:
            assert l1 == l0 and fl["production_rate"] == 0      # flat, no fabricated vertical travel
        else:
            assert (l1 - l0) / (t1 - t0) == pytest.approx(fl["production_rate"])


# ---- compare --------------------------------------------------------------------
def test_compare_returns_exactly_the_cpm_diff_and_baseline_is_untouched():
    client, ids, h = make_authed()
    bid = str(ids["compare_baseline"])
    r = client.get(f"/projects/{ids['project']}/compare", headers=h, params={"baseline": bid})
    assert r.status_code == 200
    b = r.json()
    assert b["duration_changes"] == [{"code": "A", "baseline": 4, "current": 5}]
    assert b["added_activities"] == [] and b["removed_activities"] == []
    # baseline untouched → repeating the compare yields an identical diff
    again = client.get(f"/projects/{ids['project']}/compare", headers=h, params={"baseline": bid}).json()
    assert again == b


def test_compare_unknown_baseline_is_404():
    client, ids, h = make_authed()
    r = client.get(f"/projects/{ids['project']}/compare", headers=h, params={"baseline": str(uuid.uuid4())})
    assert r.status_code == 404
