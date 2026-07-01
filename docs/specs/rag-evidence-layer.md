# Component: RAG Evidence Layer  (Roadmap Phase 5 / M3, §5.4)

## Purpose
The retrieval substrate the narrative generator cites from: index project documents + schedule
versions + observations so every narrative claim can point at real, resolvable evidence. Per ADR 0005
this is a **separate evidence layer, not the schedule brain** — it retrieves and cites; it never
computes schedule facts (those come from the deterministic engines).

## Behavior / interface
- **Ingest + chunk** (with a stable `citation_id` + provenance per chunk): spec sections, RFIs /
  submittals, daily logs, prior narratives, schedule-version diffs, and SRA/EVM/DCMA outputs.
- **Index:** pgvector embeddings + lexical **BM25**, combined as a hybrid score (ADR 0002 — pgvector
  lives in Postgres, logically separate from the authoritative control tables).
- `retrieve(query, k) -> [EvidenceChunk]` — each chunk carries `citation_id`, source pointer, span,
  timestamp, and score. Every `citation_id` resolves back to the exact source span.

## Locked decisions that apply
ADR 0005 (separate evidence layer; never authoritative), ADR 0002 (pgvector projection, not truth),
ADR 0001 (provenance), ADR 0008 (TDD).

## Tests to write FIRST
- **golden:** a fixed corpus + query returns the expected top-k chunks; each returned `citation_id`
  resolves to the exact source span it claims.
- **contract (citation integrity — headline):** **every** returned `citation_id` resolves to a real
  chunk; the layer can never emit a citation that doesn't resolve (no fabricated IDs); every chunk
  carries complete provenance (source, span, timestamp).
- **property (Hypothesis):** retrieval is deterministic given the index + query + seed; hybrid score
  ordering is stable; an empty/irrelevant query returns an empty set rather than a hallucinated hit.
- **(eval, non-CI-gating):** retrieval recall / faithfulness on a labeled query set, tracked over time.

## Public data for validation
Synthetic construction documents generated alongside the synthetic schedules (the test-data factory),
plus optional public spec/RFI samples. No proprietary corpus required.

## Definition of done
100% citation resolution (no fabricated IDs); deterministic retrieval; provenance complete on every
chunk; coverage ≥ 90%. Foundation for the narrative generator (M3).
