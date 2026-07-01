"""Contract (citation integrity — the headline guarantee): every returned citation_id resolves to a
real chunk (no fabricated IDs), an unknown id never resolves, and every chunk carries complete
provenance whose span points back into the verbatim source. RED until scheduling_platform.rag exists.
"""
from __future__ import annotations

import pytest

from _rag import build, corpus
from scheduling_platform import rag

pytestmark = pytest.mark.contract


def test_duplicate_document_ids_are_rejected_at_ingest():
    # Citation integrity requires globally-resolvable ids. Two documents sharing an id would make
    # citation_ids (source_id#ordinal) collide, so a citation could resolve to a span the claim was
    # never based on. The layer must refuse to build rather than emit ambiguous provenance.
    docs = (
        rag.Document(id="dup", text="Alpha beta gamma delta.", timestamp="2026-01-01"),
        rag.Document(id="dup", text="Wholly different sentence here.", timestamp="2026-01-02"),
    )
    with pytest.raises(ValueError):
        rag.build_index(docs, seed=0)


def test_every_returned_citation_resolves_and_is_real():
    idx = build()
    real_ids = {c.citation_id for c in idx.chunks}
    for query in ("concrete curing ACI 308", "Zone A rebar", "curtain wall design release"):
        for h in idx.retrieve(query, k=10):
            assert h.citation_id in real_ids          # never fabricated
            assert idx.resolve(h.citation_id) is not None


def test_unknown_citation_id_does_not_resolve():
    idx = build()
    assert idx.resolve("rfi-017#9999") is None
    assert idx.resolve("does-not-exist") is None


def test_every_chunk_carries_complete_provenance():
    idx = build()
    docs = {d.id: d for d in corpus()}
    assert idx.chunks
    for c in idx.chunks:
        p = c.provenance
        # source + raw-input pointer + timestamp + model version (CLAUDE.md provenance rule)
        assert p["source_id"] == c.source_id
        assert tuple(p["span"]) == tuple(c.span)
        assert p["timestamp"] == c.timestamp
        assert p["embedding_model"]      # model_version pointer
        assert p["ingested_by"]          # engine pointer ("where did this come from?")
        # the raw-input pointer resolves to the verbatim source span
        start, end = c.span
        assert docs[c.source_id].text[start:end] == c.text
