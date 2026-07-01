"""Fixtures for the narrative-generator tests: a fixed scenario (deterministic engine facts + method +
required sections), an evidence index, a stubbed LLM, and recorded good/tampered narratives.

The LLM is stubbed; its prose is never asserted. The tests assert faithfulness: every number in the
prose reconciles to an engine fact, every citation resolves, the method label matches, required
sections are present, and a tampered number is rejected.
"""
from __future__ import annotations

from scheduling_platform import agent, narrative, rag


def evidence():
    docs = (
        rag.Document(id="rfi-017", timestamp="2026-03-14",
                     text="The concrete pour for Zone A was delayed pending rebar inspection."),
        rag.Document(id="daily-0312", timestamp="2026-03-12",
                     text="No concrete was delivered because of the rebar inspection hold."),
    )
    return rag.build_index(docs, seed=0)


def _cids():
    chunks = evidence().chunks
    return chunks[0].citation_id, chunks[1].citation_id   # rfi-017#0, daily-0312#0


SCENARIO = {
    "question": "Why is the project late and by how much?",
    "method": "AACE RP 29R-03 MIP 3.7",
    "facts": {"delay_days": 12, "float_consumed_days": 5, "spi_t": 0.86, "pct_complete": 47},
    "required_sections": ("summary", "delay_analysis", "evidence"),
}


def good_narrative():
    cid_rfi, cid_log = _cids()
    return narrative.Narrative(
        method="AACE RP 29R-03 MIP 3.7",
        sections=(
            ("summary", "The project is 12 days behind schedule, with an SPI(t) of 0.86 at 47% complete."),
            ("delay_analysis", "The Zone A concrete pour consumed 5 days of critical float."),
            ("evidence", "The rebar inspection hold is documented in the RFI and the daily log."),
        ),
        claims=(
            agent.Claim(fact_key="delay_days", value=12, citation_id=cid_rfi),
            agent.Claim(fact_key="spi_t", value=0.86, citation_id=cid_rfi),
            agent.Claim(fact_key="pct_complete", value=47, citation_id=cid_rfi),
            agent.Claim(fact_key="float_consumed_days", value=5, citation_id=cid_log),
        ),
    )


def tampered_narrative():
    # the LLM altered a number in the prose (13) that no engine fact supports
    g = good_narrative()
    sections = (
        ("summary", "The project is 13 days behind schedule, with an SPI(t) of 0.86 at 47% complete."),
    ) + g.sections[1:]
    return narrative.Narrative(method=g.method, sections=sections, claims=g.claims)


def unresolved_citation_narrative():
    g = good_narrative()
    claims = (agent.Claim(fact_key="delay_days", value=12, citation_id="rfi-999#7"),) + g.claims[1:]
    return narrative.Narrative(method=g.method, sections=g.sections, claims=claims)


def wrong_method_narrative():
    g = good_narrative()
    return narrative.Narrative(method="freehand estimate", sections=g.sections, claims=g.claims)


def missing_section_narrative():
    g = good_narrative()
    return narrative.Narrative(method=g.method, sections=g.sections[:2], claims=g.claims)  # drops "evidence"


def stub(narr):
    def _llm(prompt, tools):
        return narr
    return _llm
