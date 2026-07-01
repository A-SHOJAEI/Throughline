"""Contract: a narrative cannot be marked final without the human-approval step; a rejected narrative
can never be finalized; each run keeps a complete audit trail. RED until narrative exists.
"""
from __future__ import annotations

import pytest

from _narrative import SCENARIO, evidence, good_narrative, stub, tampered_narrative
from scheduling_platform import narrative

pytestmark = pytest.mark.contract


def test_narrative_cannot_be_final_without_human_approval():
    res = narrative.generate(SCENARIO, llm=stub(good_narrative()), evidence=evidence())
    assert res.status == "awaiting_approval"     # never auto-final
    assert res.status != "finalized"
    final = narrative.approve(res, approver="alice")
    assert final.status == "finalized" and final.approver == "alice"


def test_rejected_narrative_cannot_be_finalized():
    res = narrative.generate(SCENARIO, llm=stub(tampered_narrative()), evidence=evidence())
    assert res.status == "rejected"
    assert narrative.approve(res, approver="x").status == "rejected"


def test_run_records_audit_trail_through_approval():
    res = narrative.generate(SCENARIO, llm=stub(good_narrative()), evidence=evidence())
    assert [a.node for a in res.audit_trail] == ["planner", "retrieval", "draft", "validator", "human_approval"]
    final = narrative.approve(res, approver="alice")
    assert final.audit_trail[-1].node == "finalize"
    assert final.audit_trail[-1].detail.get("approver") == "alice"
