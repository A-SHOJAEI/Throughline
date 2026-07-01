# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""RAG evidence layer (Roadmap Phase 5 / M3, §5.4; docs/specs/rag-evidence-layer.md).

The retrieval substrate the narrative generator cites from. Per ADR 0005 this is a *separate evidence
layer, not the schedule brain* — it retrieves and cites real document spans; it never computes schedule
facts (those come from the deterministic engines). Per ADR 0001 every chunk carries complete
provenance and every ``citation_id`` resolves back to the exact verbatim source span.

Retrieval is a **hybrid** of lexical BM25 and a vector embedding, combined as a single score. The
implementation here is in-memory and fully deterministic (a seeded ``hashlib`` hashing embedding +
BM25, numpy only) so CI runs offline and reproducibly. The production persistence is pgvector in
Postgres (ADR 0002 — a projection over the authoritative tables, never truth); that adapter wraps the
same scoring and is exercised separately under Docker.

Design note (no-hallucination guarantee): a chunk is a retrieval candidate only if it shares at least
one (non-stopword) term with the query — BM25 is the lexical anchor and the vector half re-ranks the
candidates. An empty or out-of-vocabulary query therefore returns an empty set rather than a
semantically "nearest" but unfounded hit.
"""
from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field, replace

import numpy as np

_EMBED_DIM = 256
_BM25_K1 = 1.5
_BM25_B = 0.75
_BM25_WEIGHT = 0.7   # lexical-anchored hybrid: BM25 dominates, the vector half re-ranks
_VEC_WEIGHT = 0.3

# A small, domain-agnostic stopword set so common words do not anchor retrieval.
_STOPWORDS = frozenset({
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "at", "for", "by", "with", "as", "is",
    "are", "was", "were", "be", "been", "that", "this", "it", "its", "all", "no", "not", "because",
    "due", "shall", "during", "from", "into", "per", "month", "was",
})

_TOKEN_RE = re.compile(r"[a-z0-9]+")
# A sentence: a run of non-whitespace text up to a period that ends a sentence (followed by space/EOL),
# or the trailing run with no terminal period. `.` does not match newlines (no DOTALL).
_SENTENCE_RE = re.compile(r"\S.*?(?:\.(?=\s|$)|$)")


@dataclass(frozen=True)
class Document:
    id: str
    text: str
    timestamp: str
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class EvidenceChunk:
    citation_id: str
    source_id: str
    span: tuple           # (start, end) char offsets into the source document
    text: str
    timestamp: str
    score: float
    provenance: dict


def _tokenize(text: str) -> list:
    return [t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS]


def _embed(tokens, seed: int) -> np.ndarray:
    """A deterministic signed-hashing embedding (no model download). Stable across processes because
    it uses hashlib, not the salted built-in hash()."""
    vec = np.zeros(_EMBED_DIM, dtype=np.float64)
    for tok in tokens:
        # a content hash for a deterministic signed-hashing embedding — NOT a security primitive.
        digest = hashlib.md5(f"{seed}:{tok}".encode(), usedforsecurity=False).digest()
        idx = int.from_bytes(digest[:4], "big") % _EMBED_DIM
        sign = 1.0 if digest[4] & 1 else -1.0
        vec[idx] += sign
    norm = float(np.linalg.norm(vec))
    return vec / norm if norm > 0 else vec


class EvidenceIndex:
    """An in-memory hybrid (BM25 + vector) index over a document corpus."""

    def __init__(self, documents, *, seed: int = 0):
        documents = list(documents)
        ids = [d.id for d in documents]
        if len(ids) != len(set(ids)):
            dupes = sorted({i for i in ids if ids.count(i) > 1})
            raise ValueError(
                f"duplicate Document id(s) {dupes}: citation_ids must be globally unique so every "
                "citation resolves to the exact source span it claims (ADR 0001)"
            )
        self._seed = seed
        self._chunks: list = []
        self._by_id: dict = {}
        self._tf: list = []          # per-chunk {term: count}
        self._lengths: list = []     # per-chunk token count
        self._embeddings: list = []  # per-chunk np.ndarray
        df: dict = {}

        for doc in documents:
            for ordinal, (start, end) in enumerate(self._sentence_spans(doc.text)):
                text = doc.text[start:end]
                tokens = _tokenize(text)
                if not tokens:
                    continue
                citation_id = f"{doc.id}#{ordinal}"
                provenance = {
                    "source_id": doc.id,
                    "span": (start, end),
                    "timestamp": doc.timestamp,
                    "embedding_model": f"hashing-{_EMBED_DIM}/seed{seed}",
                    "ingested_by": "scheduling_platform.rag",
                }
                chunk = EvidenceChunk(citation_id=citation_id, source_id=doc.id, span=(start, end),
                                      text=text, timestamp=doc.timestamp, score=0.0,
                                      provenance=provenance)
                counts: dict = {}
                for t in tokens:
                    counts[t] = counts.get(t, 0) + 1
                for t in counts:
                    df[t] = df.get(t, 0) + 1
                self._chunks.append(chunk)
                self._by_id[citation_id] = chunk
                self._tf.append(counts)
                self._lengths.append(len(tokens))
                self._embeddings.append(_embed(tokens, seed))

        self._n = len(self._chunks)
        self._avgdl = (sum(self._lengths) / self._n) if self._n else 0.0
        self._idf = {t: math.log(1 + (self._n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    @staticmethod
    def _sentence_spans(text: str):
        return [(m.start(), m.end()) for m in _SENTENCE_RE.finditer(text)]

    @property
    def chunks(self) -> tuple:
        return tuple(self._chunks)

    def resolve(self, citation_id: str):
        """Return the chunk for a citation_id, or None — a citation can never be fabricated."""
        return self._by_id.get(citation_id)

    def _bm25(self, query_terms, i: int) -> float:
        tf, dl = self._tf[i], self._lengths[i]
        score = 0.0
        for t in query_terms:
            f = tf.get(t, 0)
            if f == 0:
                continue
            idf = self._idf.get(t, 0.0)
            denom = f + _BM25_K1 * (1 - _BM25_B + _BM25_B * dl / self._avgdl)
            score += idf * (f * (_BM25_K1 + 1)) / denom
        return score

    def retrieve(self, query: str, k: int) -> list:
        query_terms = _tokenize(query)
        if not query_terms or self._n == 0:
            return []

        bm25 = [self._bm25(query_terms, i) for i in range(self._n)]
        candidates = [i for i in range(self._n) if bm25[i] > 0]   # lexical anchor — no hallucinated hits
        if not candidates:
            return []

        max_bm25 = max(bm25[i] for i in candidates)
        q_emb = _embed(query_terms, self._seed)
        scored = []
        for i in candidates:
            bm25_norm = bm25[i] / max_bm25
            cosine = max(0.0, float(np.dot(q_emb, self._embeddings[i])))
            score = _BM25_WEIGHT * bm25_norm + _VEC_WEIGHT * cosine
            scored.append((score, self._chunks[i].citation_id, i))

        # deterministic total order: score desc, then citation_id asc as a stable tie-break
        scored.sort(key=lambda s: (-s[0], s[1]))
        return [replace(self._chunks[i], score=score) for score, _cid, i in scored[:k]]


def build_index(documents, *, seed: int = 0) -> EvidenceIndex:
    """Ingest + chunk a document corpus into a hybrid evidence index."""
    return EvidenceIndex(documents, seed=seed)
