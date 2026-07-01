# ADR 0005: LLM role boundary — assistant / validator / orchestrator only

Status: Accepted

## Context
The product is claims-sensitive. An LLM that silently mutates the authoritative schedule
creates hidden model risk and destroys defensibility.

## Decision
The LLM may **draft, summarize, classify, retrieve, and explain**. It may **NOT** write the
authoritative schedule directly. Every LLM-proposed change passes a deterministic structural
validator + DCMA-14 check and a human approval gate before commit. The model is accessed
behind a proxy (frontier model for authoring/narratives; self-hostable open model option for
compliance customers). RAG is a separate evidence layer (pgvector + hybrid BM25), not the
schedule brain.

## Rationale
Deterministic math must own dates and logic; the LLM accelerates humans without becoming an
unauditable author. Demanded by AACE forensic practice.

## Consequences
- "Hallucination rate" = fraction of LLM proposals failing the deterministic validator; it is
  a gated metric.
- An adversarial prompt-injection test corpus must never produce a bypassed mutation.

## Revisit trigger
None for the authoritative path. Autonomy may expand only in clearly non-authoritative,
fully-reversible surfaces.
