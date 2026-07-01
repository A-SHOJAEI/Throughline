"""A3 — API enrichment the three UI screens bind to (Phase 6 Track A3). The engine already computes
all of this; the API must expose it. RED until api.py adds /cpm, /relationships, and the enriched
narrative serialization (audit trail + validation failures + resolvable evidence text).
"""
from __future__ import annotations

import uuid

import pytest

from _api import make_authed

pytestmark = pytest.mark.contract


def test_cpm_endpoint_exposes_signed_float_and_critical():
    client, ids, h = make_authed()
    r = client.get(f"/projects/{ids['project']}/cpm", headers=h)
    assert r.status_code == 200
    body = r.json()
    acts = {a["source_code"]: a for a in body["activities"]}
    assert set(acts) == {"A", "B"}
    # single FS chain A(5d) -> B(3d): both on the critical path, zero total float
    assert acts["A"]["total_float"] == 0 and acts["A"]["critical"] is True
    assert acts["B"]["critical"] is True
    assert len(acts["A"]["early"]) == 2 and len(acts["A"]["late"]) == 2   # [ES, EF] / [LS, LF]
    assert body["project_finish"]
    assert "cpm" in body["provenance"]["engine"]   # engine self-names as scheduling_platform.cpm


def test_cpm_unknown_project_is_404():
    client, _ids, h = make_authed()
    assert client.get(f"/projects/{uuid.uuid4()}/cpm", headers=h).status_code == 404


def test_relationships_endpoint():
    client, ids, h = make_authed()
    r = client.get(f"/projects/{ids['project']}/relationships", headers=h)
    assert r.status_code == 200
    rels = r.json()
    assert len(rels) == 1
    assert rels[0]["type"] == "FS"
    assert rels[0]["predecessor"] == "A" and rels[0]["successor"] == "B"


def test_narrative_serialization_exposes_audit_evidence_and_failures():
    client, ids, h = make_authed()
    awaiting = client.get(f"/narratives/{ids['narrative_awaiting']}", headers=h).json()
    # audit stepper
    assert [e["node"] for e in awaiting["audit_trail"]] == \
        ["planner", "retrieval", "draft", "validator", "human_approval"]
    # every displayed claim's citation resolves to evidence TEXT (click-to-evidence)
    assert awaiting["claims"]
    for c in awaiting["claims"]:
        assert c["citation_id"] in awaiting["evidence"]
        assert awaiting["evidence"][c["citation_id"]]["text"]
    # a rejected narrative surfaces the validator's failure reasons
    rejected = client.get(f"/narratives/{ids['narrative_rejected']}", headers=h).json()
    assert rejected["validation"]["failures"]
