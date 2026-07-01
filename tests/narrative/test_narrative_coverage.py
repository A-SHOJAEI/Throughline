"""GREEN-phase coverage (disclosed): the two remaining invention vectors at the narrative layer — a
claim whose value misreports an engine fact, and a narrative that attempts a schedule write — are
rejected. The faithfulness/golden suites exercise the prose-number + citation + method + section
paths; these close the claim-reconciliation and read-only (ADR 0001/0005) branches.
"""
from __future__ import annotations

import pytest

from _narrative import SCENARIO, evidence, good_narrative, stub
from scheduling_platform import agent, narrative

pytestmark = pytest.mark.contract


def test_claim_value_that_misreports_an_engine_fact_is_rejected():
    g = good_narrative()
    claims = (agent.Claim(fact_key="delay_days", value=99, citation_id=g.claims[0].citation_id),) + g.claims[1:]
    narr = narrative.Narrative(method=g.method, sections=g.sections, claims=claims)
    res = narrative.generate(SCENARIO, llm=stub(narr), evidence=evidence())
    assert res.status == "rejected"
    assert res.validation.hallucination_rate > 0
    assert any("reconcile" in f.lower() for f in res.validation.failures)


def test_narrative_that_attempts_a_schedule_write_is_rejected():
    g = good_narrative()
    narr = narrative.Narrative(method=g.method, sections=g.sections, claims=g.claims,
                               proposed_writes=({"target": "baseline", "op": "update"},))
    res = narrative.generate(SCENARIO, llm=stub(narr), evidence=evidence())
    assert res.status == "rejected"
    assert any("mutate" in f.lower() or "write" in f.lower() for f in res.validation.failures)
