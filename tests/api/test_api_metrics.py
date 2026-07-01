"""EVM + Earned Schedule metrics endpoint (controls deepening). GET /metrics exposes the Lipke-validated
evm.py engine over the progress timeline (physical-progress EV). RED until the endpoint exists.
"""
from __future__ import annotations

import uuid

import pytest

from _api import make_authed

pytestmark = pytest.mark.contract


def _apply(client, pid, h, code, pct, conf=0.95):
    return client.post(f"/projects/{pid}/progress", headers=h, json={
        "source_system": "manual", "confidence": conf, "est_pct": pct, "candidate_activity": [code],
        "provenance_uri": "manual://pm", "status_ts": "2026-06-10T09:00:00"})


def test_metrics_endpoint_wires_the_evm_engine():
    client, ids, h = make_authed()
    pid = ids["project"]
    _apply(client, pid, h, "A", 1.0)   # A (duration 5) complete; B (3) not started
    m = client.get(f"/projects/{pid}/metrics", headers=h)
    assert m.status_code == 200
    b = m.json()
    # EVM identities hold → the evm.py engine is wired, not reinvented
    assert b["sv"] == pytest.approx(b["ev"] - b["pv"])
    assert b["cv"] == pytest.approx(b["ev"] - b["ac"])
    if b["pv"]:
        assert b["spi"] == pytest.approx(b["ev"] / b["pv"])
    # physical-progress EV = %C × BAC: A done (5) of total budget 8
    assert b["ev"] == pytest.approx(5.0)
    assert b["bac"] == pytest.approx(8.0)
    # Earned Schedule present + the EV source is explicit/traceable
    assert "es" in b and "sv_t" in b and "spi_t" in b
    assert b["provenance"]["ev_source"] == "physical-progress"


def test_metrics_rules_of_credit_when_no_capture_progress():
    client, ids, h = make_authed()
    b = client.get(f"/projects/{ids['project']}/metrics", headers=h).json()
    assert b["ev"] == pytest.approx(0.0)   # nothing applied yet
    assert b["provenance"]["ev_source"] == "rules-of-credit"


def test_metrics_scoped_and_404():
    client, _ids, h = make_authed()
    assert client.get(f"/projects/{uuid.uuid4()}/metrics", headers=h).status_code == 404
