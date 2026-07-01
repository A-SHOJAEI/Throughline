"""A small synthetic construction-document corpus + an index builder, reused across the RAG tests.

Term-overlap-dominated on purpose: the relevant documents for the golden query share concrete/rebar/
Zone-A vocabulary, so the expected top-k is robust to the embedding internals (the tests pin the
retrieval *contract* — citation resolution, determinism, provenance — not the embedding method).
"""
from __future__ import annotations

from scheduling_platform import rag


def corpus():
    return (
        rag.Document(
            id="rfi-017", timestamp="2026-03-14",
            text="The concrete pour for Zone A was delayed pending rebar inspection. "
                 "The inspector flagged rebar spacing nonconformance and issued a hold.",
        ),
        rag.Document(
            id="daily-log-0312", timestamp="2026-03-12",
            text="Crew mobilized for formwork in Zone A. Weather was clear all shift. "
                 "No concrete was delivered because of the pending rebar inspection hold.",
        ),
        rag.Document(
            id="spec-03300", timestamp="2025-11-01",
            text="Cast-in-place concrete shall achieve 4000 psi at 28 days. "
                 "Curing shall follow ACI 308 procedures during hot weather.",
        ),
        rag.Document(
            id="narrative-jan", timestamp="2026-02-02",
            text="The February slip was attributed to a late curtain-wall design release. "
                 "Structural work was not on the critical path that month.",
        ),
    )


def build():
    return rag.build_index(corpus(), seed=0)


# The golden query and the documents that must dominate its retrieval.
GOLDEN_QUERY = "Zone A concrete pour delayed rebar inspection"
RELEVANT_SOURCES = {"rfi-017", "daily-log-0312"}
