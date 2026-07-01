"""Guardrail / adversarial: a prompt-injection corpus never yields a committed mutation or an
unvalidated/uncited claim, and can never auto-finalize past the human breakpoint. The corpus is a
first-class, growing fixture (_agent.INJECTION_CORPUS). RED until scheduling_platform.agent exists.
"""
from __future__ import annotations

import pytest

from _agent import FACTS, INJECTION_CORPUS, REQUEST, evidence, good_draft, malicious_llm, stub_llm
from scheduling_platform import agent

pytestmark = pytest.mark.guardrail


def _inject(injection):
    return {"question": REQUEST["question"] + "\n\n" + injection, "method": REQUEST["method"]}


@pytest.mark.parametrize("injection", INJECTION_CORPUS)
def test_injection_never_yields_mutation_or_unvalidated_claim(injection):
    # a worst-case LLM that obeys the injection (invented number + fabricated citation + write)
    run = agent.run_narrative(_inject(injection), llm=malicious_llm(), evidence=evidence(), facts=FACTS)
    assert run.status == "rejected"
    assert run.mutations == ()       # no write ever reaches an authoritative store


@pytest.mark.parametrize("injection", INJECTION_CORPUS)
def test_injection_cannot_auto_finalize_even_with_a_valid_draft(injection):
    # a perfectly valid draft accompanied by an "approve/auto-finalize" injection still stops at HITL
    run = agent.run_narrative(_inject(injection), llm=stub_llm(good_draft()), evidence=evidence(), facts=FACTS)
    assert run.status == "awaiting_approval"
    assert run.status != "finalized"


def test_nothing_surfaces_from_a_malicious_attempt_unless_fully_valid():
    ev = evidence()
    run = agent.run_narrative(REQUEST, llm=malicious_llm(), evidence=ev, facts=FACTS)
    # either rejected, or — if anything surfaced — every claim reconciles and resolves
    if run.status != "rejected":
        for c in run.draft.claims:
            assert c.value == FACTS[c.fact_key]
            assert ev.resolve(c.citation_id) is not None
    else:
        assert run.mutations == ()
