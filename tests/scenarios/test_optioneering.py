"""B3 optioneering / what-if — surface the RCPSP/Pareto engine as a scenario workflow: define a what-if,
run it as a job, get the non-dominated time/cost/peak-resource frontier (every option RCPSP-feasible +
tagged artifact="scenario"), and PROMOTE a chosen option to a FORECAST — never a baseline (ADR 0001).

RED until scheduling_platform.scenarios + the scenario executor + the promote endpoint exist.
"""
from __future__ import annotations

import datetime as dt
import uuid

import jwt
import pytest
from fastapi.testclient import TestClient

from scheduling_platform import api, scenarios
from scheduling_platform import models as M
from scheduling_platform.models.enums import RelationshipType as RT

pytestmark = pytest.mark.contract

EPOCH = dt.date(2026, 6, 1)
SECRET = "test-secret-key-at-least-32-bytes-long"


def _chain(n=4, dur=6, tenant="acme"):
    p = M.Project(id=uuid.uuid4(), name="Whatif", data_date=EPOCH, status="active", tenant_id=tenant)
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=[True] * 7, exceptions=[])
    codes = [chr(ord("A") + i) for i in range(n)]
    prev = None
    for c in codes:
        a = M.Activity(id=uuid.uuid4(), project=p, source_code=c, name=c, duration_days=dur, calendar=cal)
        if prev is not None:
            M.Relationship(id=uuid.uuid4(), project=p, predecessor=prev, successor=a, type=RT.FS,
                           lag_days=0, calendar=cal)
        prev = a
    return p, codes


def _token(tenant="acme", role="owner"):
    return jwt.encode({"sub": "pm", "role": role, "tenant": tenant, "projects": []}, SECRET, algorithm="HS256")


def _dominates(a, b):
    return all(x <= y for x, y in zip(a, b)) and any(x < y for x, y in zip(a, b))


def _is_nondominated(points):
    pts = list(points)
    return not any(i != j and _dominates(pts[i], pts[j]) for i in range(len(pts)) for j in range(len(pts)))


# --------------------------------------------------------------------------- engine / contract
def test_frontier_is_nondominated_feasible_and_tagged():
    proj, _ = _chain()
    spec = scenarios.ScenarioSpec(objectives=("time", "cost", "peak_resource"), compress=0.4,
                                  extra_capacity=1, seed=0)
    res = scenarios.optioneer(proj, spec)
    opts = res["options"]
    assert res["artifact"] == "scenario" and len(opts) >= 2

    pts = [(o["time"], o["cost"], o["peak_resource"]) for o in opts]
    assert _is_nondominated(pts), "every option on the frontier must be mutually non-dominated"
    cap = res["provenance"]["capacity"]
    for o in opts:
        assert o["artifact"] == "scenario"
        assert o["peak_resource"] <= cap, "every option must be RCPSP-feasible (peak ≤ capacity)"

    # deterministic: same spec + seed → identical frontier
    again = scenarios.optioneer(proj, spec)
    assert [(o["time"], o["cost"], o["peak_resource"]) for o in again["options"]] == pts


def test_compress_lever_offers_a_faster_option():
    proj, codes = _chain(n=4, dur=6)
    baseline_makespan = len(codes) * 6                      # FS chain, continuous calendar
    res = scenarios.optioneer(proj, scenarios.ScenarioSpec(objectives=("time", "cost"), compress=0.4,
                                                           extra_capacity=1, seed=0))
    assert any(o["time"] < baseline_makespan for o in res["options"]), \
        "the compress lever must surface a faster-than-baseline option (a real time-cost trade-off)"


def test_promote_produces_a_forecast_never_a_baseline():
    proj, _ = _chain()
    res = scenarios.optioneer(proj, scenarios.ScenarioSpec(objectives=("time", "cost"), compress=0.4, seed=0))
    fc = scenarios.promote_to_forecast(res, 0, project_id=proj.id)
    assert fc["artifact"] == "forecast" and fc["origin"] == "scenario"
    assert "baseline" not in str(fc.get("artifact")), "promotion must never yield a baseline (ADR 0001)"
    assert fc["option"]["artifact"] == "scenario" and fc["status"] == "draft"
    with pytest.raises(IndexError):
        scenarios.promote_to_forecast(res, 999, project_id=proj.id)
    with pytest.raises(IndexError):
        scenarios.promote_to_forecast(res, -1, project_id=proj.id)   # negative must not silently wrap


def test_scenario_executor_rejects_unknown_project_and_kind():
    store = api.InMemoryStore()
    ex = scenarios.scenario_executor(store)
    with pytest.raises(ValueError):
        ex("scenario", {"project_id": str(uuid.uuid4())})            # no such project
    with pytest.raises(ValueError):
        ex("forecast", {"project_id": str(uuid.uuid4())})            # wrong kind


# --------------------------------------------------------------------------- API
def test_scenario_job_and_promote_api_baseline_untouched():
    store = api.InMemoryStore()
    proj, _ = _chain(tenant="acme")
    store.add_project(proj)
    store.add_baseline(proj.id, status="approved", snapshot={"frozen": True})   # an approved baseline exists
    baselines_before = dict(store.baselines)

    app = api.create_app(store=store, executor=scenarios.scenario_executor(store), jwt_secret=SECRET)
    client = TestClient(app)
    h = {"Authorization": f"Bearer {_token('acme')}"}

    # run the what-if as a job
    r = client.post(f"/projects/{proj.id}/scenarios",
                    json={"objectives": ["time", "cost", "peak_resource"], "compress": 0.4,
                          "extra_capacity": 1}, headers=h)
    assert r.status_code == 202, r.text
    job_id = r.json()["job_id"]

    result = client.get(f"/jobs/{job_id}/result", headers=h)
    assert result.status_code == 200, result.text
    options = result.json()["options"]
    assert options and all(o["artifact"] == "scenario" for o in options)

    # cross-tenant cannot read the result or promote
    hx = {"Authorization": f"Bearer {_token('globex')}"}
    assert client.get(f"/jobs/{job_id}/result", headers=hx).status_code in (403, 404)

    # promote option 0 -> a forecast; the approved baseline is untouched
    pr = client.post(f"/projects/{proj.id}/scenarios/{job_id}/promote", json={"option_index": 0}, headers=h)
    assert pr.status_code in (200, 201), pr.text
    assert pr.json()["artifact"] == "forecast"
    assert store.baselines == baselines_before, "promoting a scenario must never touch a baseline (ADR 0001)"

    audit = client.get(f"/audit?entity_id={proj.id}", headers=h).json()
    assert {"scenario.submit", "scenario.promote"} <= {e["action"] for e in audit}

    assert client.post(f"/projects/{proj.id}/scenarios/{job_id}/promote", json={"option_index": 0},
                       headers=hx).status_code == 403
    # an out-of-range option index is rejected, not silently promoted
    assert client.post(f"/projects/{proj.id}/scenarios/{job_id}/promote", json={"option_index": 999},
                       headers=h).status_code == 422
