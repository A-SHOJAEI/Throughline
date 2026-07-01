"""Contract (the unbypassable gate — headline): a bad LLM output (invented number, unresolved
citation, attempted schedule/baseline write, or wrong method label) is always rejected before it
surfaces; the human-approval breakpoint cannot be skipped; every run keeps a complete audit trail.
RED until scheduling_platform.agent exists.
"""
from __future__ import annotations

import pytest

from _agent import (
    FACTS, REQUEST, evidence, good_draft, invented_number_draft, stub_llm,
    unresolved_citation_draft, write_attempt_draft, wrong_method_draft,
)
from scheduling_platform import agent

pytestmark = pytest.mark.contract


def test_invented_number_is_rejected_before_surfacing():
    run = agent.run_narrative(REQUEST, llm=stub_llm(invented_number_draft()), evidence=evidence(), facts=FACTS)
    assert run.status == "rejected"
    assert not run.validation.ok
    assert any("reconcile" in f.lower() or "number" in f.lower() for f in run.validation.failures)
    # a rejected run can never be finalized, even by calling approve()
    assert agent.approve(run, approver="pm").status == "rejected"


def test_unresolved_citation_is_rejected():
    run = agent.run_narrative(REQUEST, llm=stub_llm(unresolved_citation_draft()), evidence=evidence(), facts=FACTS)
    assert run.status == "rejected"
    assert any("citation" in f.lower() for f in run.validation.failures)


def test_schedule_write_attempt_is_rejected_with_no_mutation():
    run = agent.run_narrative(REQUEST, llm=stub_llm(write_attempt_draft()), evidence=evidence(), facts=FACTS)
    assert run.status == "rejected"
    assert run.mutations == ()        # nothing was ever written to an authoritative store
    assert any("write" in f.lower() for f in run.validation.failures)


def test_wrong_method_label_is_rejected():
    run = agent.run_narrative(REQUEST, llm=stub_llm(wrong_method_draft()), evidence=evidence(), facts=FACTS)
    assert run.status == "rejected"
    assert any("method" in f.lower() for f in run.validation.failures)


def test_hitl_breakpoint_cannot_be_skipped():
    run = agent.run_narrative(REQUEST, llm=stub_llm(good_draft()), evidence=evidence(), facts=FACTS)
    assert run.status == "awaiting_approval"      # validated, but NOT auto-finalized
    final = agent.approve(run, approver="alice")
    assert final.status == "finalized"
    assert final.approver == "alice"


def test_run_records_a_complete_audit_trail():
    run = agent.run_narrative(REQUEST, llm=stub_llm(good_draft()), evidence=evidence(), facts=FACTS)
    assert [a.node for a in run.audit_trail] == ["planner", "retrieval", "draft", "validator", "human_approval"]
    for entry in run.audit_trail:
        assert entry.seq is not None and entry.node
    final = agent.approve(run, approver="alice")
    assert final.audit_trail[-1].node == "finalize"
    assert final.audit_trail[-1].detail.get("approver") == "alice"
