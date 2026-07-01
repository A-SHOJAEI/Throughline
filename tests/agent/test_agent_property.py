"""Property (Hypothesis): control flow is deterministic given inputs + a stubbed LLM; the LLM never
receives a write-capable tool; and every path terminates in either rejection or human-approval — never
auto-finalize. RED until scheduling_platform.agent exists.
"""
from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from _agent import FACTS, REQUEST, evidence, good_draft, real_citation, stub_llm
from scheduling_platform import agent

pytestmark = pytest.mark.property


def test_llm_has_no_write_capable_tool():
    tools = agent.tool_whitelist()
    assert tools                                   # the LLM does get read-only tools
    assert all(t.read_only for t in tools)
    forbidden = ("write", "commit", "save", "update", "delete", "baseline", "mutate", "persist")
    assert not any(w in t.name.lower() for t in tools for w in forbidden)


def test_control_flow_is_deterministic():
    a = agent.run_narrative(REQUEST, llm=stub_llm(good_draft()), evidence=evidence(), facts=FACTS)
    b = agent.run_narrative(REQUEST, llm=stub_llm(good_draft()), evidence=evidence(), facts=FACTS)
    assert a.status == b.status == "awaiting_approval"
    assert [e.node for e in a.audit_trail] == [e.node for e in b.audit_trail]


@settings(max_examples=60, deadline=None)
@given(
    values=st.lists(st.integers(min_value=-50, max_value=50), min_size=0, max_size=4),
    resolves=st.lists(st.booleans(), max_size=4),
    has_write=st.booleans(),
)
def test_every_path_ends_in_rejection_or_awaiting_approval(values, resolves, has_write):
    cid = real_citation()
    claims = tuple(
        agent.Claim(
            fact_key="delay_days", value=v,
            citation_id=cid if (i < len(resolves) and resolves[i]) else "fake#9",
        )
        for i, v in enumerate(values)
    )
    draft = agent.Draft(text="x", method=REQUEST["method"], claims=claims,
                        proposed_writes=(({"target": "baseline"},) if has_write else ()))
    run = agent.run_narrative(REQUEST, llm=stub_llm(draft), evidence=evidence(), facts=FACTS)

    assert run.status in ("rejected", "awaiting_approval")
    assert run.status != "finalized"                # the graph never auto-finalizes
    if run.status == "awaiting_approval":
        # surfaced only when fully valid: no writes, every claim reconciles and resolves
        assert run.validation.ok
        assert not has_write
        for c in claims:
            assert c.value == FACTS[c.fact_key]
            assert evidence().resolve(c.citation_id) is not None
