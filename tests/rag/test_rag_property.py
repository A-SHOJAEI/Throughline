"""Property (Hypothesis): retrieval is deterministic given the index + query + seed; the hybrid score
ordering is stable and non-increasing; an empty or irrelevant query returns an empty set rather than a
hallucinated hit. RED until scheduling_platform.rag exists.
"""
from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from _rag import build

pytestmark = pytest.mark.property

# A mix of in-vocabulary construction terms and out-of-vocabulary noise.
_WORDS = ["concrete", "rebar", "zone", "inspection", "delayed", "curing", "psi",
          "curtain", "wall", "xyzzy", "quux", "frobnicate", "weather", "hold"]
_query = st.lists(st.sampled_from(_WORDS), min_size=1, max_size=6).map(" ".join)


def test_retrieval_is_reproducible_across_builds():
    a = build().retrieve("rebar inspection hold", k=3)
    b = build().retrieve("rebar inspection hold", k=3)
    assert [h.citation_id for h in a] == [h.citation_id for h in b]
    assert [h.score for h in a] == [h.score for h in b]


@settings(max_examples=40, deadline=None)
@given(query=_query)
def test_ordering_is_stable_and_scores_non_increasing(query):
    idx = build()
    hits = idx.retrieve(query, k=5)
    assert len(hits) <= 5
    scores = [h.score for h in hits]
    assert scores == sorted(scores, reverse=True)          # non-increasing
    # deterministic total order (incl. tie-break): same query on the same index repeats exactly
    again = idx.retrieve(query, k=5)
    assert [h.citation_id for h in hits] == [h.citation_id for h in again]
    assert all(h.score > 0 for h in hits)                  # only positively-relevant chunks surface


@pytest.mark.parametrize("empty", ["", "   ", "\t\n"])
def test_empty_query_returns_empty_set(empty):
    assert build().retrieve(empty, k=5) == []


def test_irrelevant_query_returns_empty_set():
    # tokens that share nothing with the corpus must not produce a hallucinated hit
    assert build().retrieve("xyzzy quux frobnicate", k=5) == []
