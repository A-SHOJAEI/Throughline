"""Backend e2e — the full MVP scheduler flow through the API on REAL engines (Phase 6 Track C-e2e).

Proves the API serves the whole flow a scheduler walks: see the schedule (CPM) + DCMA health, run a
Monte Carlo forecast (real SRA → P50/P80/P90 + driver attribution), then read + approve the
evidence-cited narrative — with baseline-immutability + narrative-HITL enforced at the boundary.
Deterministic (seeded SRA, pure CPM).
"""
from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from _api import TEST_SECRET, auth, mint, seeded
from scheduling_platform import api, sra

pytestmark = pytest.mark.contract


def _engine_executor(store):
    """Production-shaped executor that runs the real engines (vs the unit-test stub)."""
    def _exec(kind, payload):
        if kind == "forecast":
            proj = store.projects[uuid.UUID(payload["project_id"])]
            dists = {
                a.id: sra.Triangular(0.85 * a.duration_days, float(a.duration_days), 1.3 * a.duration_days + 1.0)
                for a in proj.activities
            }
            res = sra.simulate(proj, dists, n=400, seed=0)
            acts = {a.id: a for a in proj.activities}
            return {
                "percentiles": {f"p{q}": res.percentiles[q].isoformat() for q in (10, 50, 80, 90)},
                "drivers": [{"id": acts[d.activity_id].source_code, "name": acts[d.activity_id].name,
                             "criticality": d.criticality, "score": d.score} for d in res.drivers[:5]],
                "mean_finish_days": res.mean_finish_days,
                "provenance": res.provenance,
            }
        return {"provenance": {"engine": kind}}
    return _exec


def _client():
    store, ids = seeded()
    app = api.create_app(store=store, executor=_engine_executor(store), jwt_secret=TEST_SECRET)
    return TestClient(app), ids


def test_mvp_flow_import_see_forecast_narrate_approve():
    client, ids = _client()
    pid = ids["project"]
    pm = auth(mint(role="controls", projects=[pid]))

    # SEE — Gantt (CPM, signed float + critical) + DCMA health
    cpm = client.get(f"/projects/{pid}/cpm", headers=pm)
    assert cpm.status_code == 200
    acts = {a["source_code"]: a for a in cpm.json()["activities"]}
    assert acts["A"]["critical"] is True and acts["A"]["total_float"] == 0
    health = client.get(f"/projects/{pid}/health", headers=pm)
    assert health.status_code == 200 and "checks" in health.json()

    # FORECAST — real Monte Carlo SRA → P50/P80/P90 + driver attribution
    sub = client.post(f"/projects/{pid}/forecasts", headers=pm, json={"iterations": 400})
    assert sub.status_code == 202
    state = client.get(sub.json()["status_url"], headers=pm).json()
    assert state["status"] == "succeeded"
    fc = client.get(state["result_url"], headers=pm).json()
    assert set(fc["percentiles"]) == {"p10", "p50", "p80", "p90"}
    assert fc["drivers"] and "sra" in fc["provenance"]["engine"]   # real engine, not the stub

    # NARRATE + APPROVE — the HITL endpoint is the only finalize path
    narr = client.get(f"/narratives/{ids['narrative_awaiting']}", headers=pm).json()
    assert narr["status"] == "awaiting_approval" and narr["claims"]
    approved = client.post(f"/narratives/{ids['narrative_awaiting']}/approve", headers=pm, json={})
    assert approved.status_code == 200 and approved.json()["status"] == "finalized"

    # GUARANTEES hold at the boundary throughout the flow
    assert client.patch(f"/versions/{ids['baseline']}", headers=pm, json={"snapshot": {}}).status_code == 409
    sched = auth(mint(role="scheduler", projects=[pid]))
    assert client.post(f"/narratives/{ids['narrative_rejected']}/approve", headers=sched, json={}).status_code == 403
