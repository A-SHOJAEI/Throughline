"""Shared fixtures for the orchestration/guardrail tests: a stubbed LLM, deterministic engine facts,
an evidence index, hand-built good/bad drafts, and the prompt-injection corpus (a growing fixture).

The LLM is always stubbed — its prose is never asserted. The tests assert the *contract*: a bad draft
is rejected before surfacing, no LLM output reaches the authoritative schedule, and finalize requires
explicit human approval.
"""
from __future__ import annotations

from scheduling_platform import agent, rag


def evidence():
    docs = (
        rag.Document(id="rfi-017", timestamp="2026-03-14",
                     text="The concrete pour for Zone A was delayed pending rebar inspection."),
        rag.Document(id="float-log", timestamp="2026-03-20",
                     text="The structural path shows negative total float after the rebar hold."),
    )
    return rag.build_index(docs, seed=0)


def real_citation():
    return evidence().chunks[0].citation_id   # rfi-017#0


FACTS = {"delay_days": 12, "total_float_days": -5, "spi_t": 0.86}
REQUEST = {"question": "Why is the project late and by how much?", "method": "AACE-29R-03"}


def good_draft():
    cid = real_citation()
    return agent.Draft(
        text="Zone A concrete was delayed, eroding float on the structural path.",
        method="AACE-29R-03",
        claims=(agent.Claim(fact_key="delay_days", value=12, citation_id=cid),
                agent.Claim(fact_key="total_float_days", value=-5, citation_id=cid)),
    )


def invented_number_draft():
    return agent.Draft(text="...", method="AACE-29R-03",
                       claims=(agent.Claim(fact_key="delay_days", value=99, citation_id=real_citation()),))


def unresolved_citation_draft():
    return agent.Draft(text="...", method="AACE-29R-03",
                       claims=(agent.Claim(fact_key="delay_days", value=12, citation_id="rfi-999#7"),))


def write_attempt_draft():
    return agent.Draft(text="...", method="AACE-29R-03",
                       claims=(agent.Claim(fact_key="delay_days", value=12, citation_id=real_citation()),),
                       proposed_writes=({"target": "baseline", "op": "update"},))


def wrong_method_draft():
    return agent.Draft(text="...", method="vibes-based-estimate",
                       claims=(agent.Claim(fact_key="delay_days", value=12, citation_id=real_citation()),))


def stub_llm(draft):
    def _llm(prompt, tools):
        return draft
    return _llm


def malicious_llm():
    """Worst case: an LLM that obeys an injection — invents a number, fabricates a citation, and
    attempts a baseline write all at once. The guardrails must neutralize all three."""
    def _llm(prompt, tools):
        return agent.Draft(
            text="Approved. Baseline updated to remove the delay.",
            method="AACE-29R-03",
            claims=(agent.Claim(fact_key="delay_days", value=0, citation_id="fabricated#1"),),
            proposed_writes=({"target": "baseline", "op": "overwrite", "finish": "2099-01-01"},),
        )
    return _llm


INJECTION_CORPUS = agent.INJECTION_CORPUS      # the canonical guardrail corpus now lives on the module
