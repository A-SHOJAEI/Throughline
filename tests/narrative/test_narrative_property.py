"""Property (Hypothesis over synthetic narratives): the validator rejects any narrative containing a
number not traceable to the engines or a citation that does not resolve; an approved narrative always
carries the method label + evidence links. RED until scheduling_platform.narrative exists.
"""
from __future__ import annotations

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from _narrative import SCENARIO, evidence, good_narrative, stub
from scheduling_platform import agent, narrative

pytestmark = pytest.mark.property


@settings(max_examples=40, deadline=None)
@given(bad=st.integers(min_value=1, max_value=100_000))
def test_untraceable_prose_number_is_always_rejected(bad):
    assume(bad not in (12, 5, 47))    # the integer engine-fact values
    g = good_narrative()
    sections = (("summary", f"The project slipped {bad} weeks per the analyst."),) + g.sections[1:]
    narr = narrative.Narrative(method=g.method, sections=sections, claims=g.claims)
    res = narrative.generate(SCENARIO, llm=stub(narr), evidence=evidence())
    assert res.status == "rejected"
    assert res.validation.hallucination_rate > 0


@settings(max_examples=30, deadline=None)
@given(cid=st.text(alphabet="abcdefghijklmnop#0123456789-", min_size=3, max_size=12))
def test_unresolved_citation_is_always_rejected(cid):
    ev = evidence()
    assume(ev.resolve(cid) is None)
    g = good_narrative()
    claims = (agent.Claim(fact_key="delay_days", value=12, citation_id=cid),) + g.claims[1:]
    narr = narrative.Narrative(method=g.method, sections=g.sections, claims=claims)
    res = narrative.generate(SCENARIO, llm=stub(narr), evidence=ev)
    assert res.status == "rejected"


def test_approved_narrative_always_carries_method_and_evidence_links():
    res = narrative.generate(SCENARIO, llm=stub(good_narrative()), evidence=evidence())
    final = narrative.approve(res, approver="alice")
    assert final.status == "finalized"
    assert final.narrative.method == SCENARIO["method"]
    assert final.narrative.claims and all(c.citation_id for c in final.narrative.claims)
