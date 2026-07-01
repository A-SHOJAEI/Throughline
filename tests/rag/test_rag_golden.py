"""Golden: a fixed corpus + query returns the expected top-k chunks, and every returned citation_id
resolves to the exact source span it claims. RED until scheduling_platform.rag exists.
"""
from __future__ import annotations

import pytest

from _rag import GOLDEN_QUERY, RELEVANT_SOURCES, build, corpus

pytestmark = pytest.mark.golden


def test_top_k_returns_the_expected_relevant_chunks():
    idx = build()
    hits = idx.retrieve(GOLDEN_QUERY, k=3)
    assert len(hits) >= 2
    top_sources = {h.source_id for h in hits}
    # the two concrete-delay documents dominate; the spec + unrelated prior narrative do not
    assert RELEVANT_SOURCES <= top_sources
    assert "spec-03300" not in top_sources
    assert "narrative-jan" not in top_sources
    # the single best hit is the RFI sentence about the delayed pour
    assert hits[0].source_id == "rfi-017"
    assert "delayed" in hits[0].text.lower()


def test_citation_id_resolves_to_the_exact_source_span():
    idx = build()
    docs = {d.id: d for d in corpus()}
    hits = idx.retrieve("rebar inspection hold", k=4)
    assert hits
    for h in hits:
        resolved = idx.resolve(h.citation_id)
        assert resolved is not None
        assert resolved.citation_id == h.citation_id
        # the recorded span points back to the verbatim source text
        start, end = h.span
        assert docs[h.source_id].text[start:end] == h.text
        assert resolved.text == h.text
