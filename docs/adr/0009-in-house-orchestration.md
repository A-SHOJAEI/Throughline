# ADR 0009: In-house deterministic orchestration for the narrative pipeline (no agent-framework dependency)

Status: Accepted (2026-06-02)

## Context
The M3 narrative pipeline needs a stateful flow: planner → retrieval → draft(LLM) → validator →
human-approval → finalize. The roadmap, the playbook, and the original M3 spec named **LangGraph** as
the orchestration substrate. But: LangGraph/LangChain are not installed; the codebase is deliberately
pure-Python/NumPy with a minimal, ADR-justified dependency footprint; and M3 requires **deterministic,
offline CI** plus an **auditable, claims-grade guardrail gate** (ADR 0005).

## Decision
Implement the orchestration graph as an **in-house deterministic state machine** (a small nodes+edges
executor) — **no langgraph/langchain dependency**. The safety-critical parts — the validator
(number-reconciliation, citation-resolution, schedule-write prevention) and the human-in-the-loop
approval breakpoint — are in-house deterministic code regardless of any framework. Pending-approval
state is persisted in **PostgreSQL** (the audited system of record), not a framework checkpoint backend.

## Rationale
- The guardrail gate is the safety mechanism; it must be owned, auditable, and offline-deterministic —
  it can never be delegated to a third-party framework in the trust path.
- M3's flow is a simple, near-linear state machine; a heavyweight agent framework adds a large
  transitive dependency surface and version churn without proportional benefit.
- Determinism + offline CI are trivial in-house (stubbed LLM); HITL durability is better served by
  persisting pending state in the relational store we already audit.
- Minimal dependency footprint with the safety path fully under test is central to a claims-grade product.

## Consequences
- The graph executor + validator + HITL approval are first-class, fully-tested in-house modules.
- The LLM is accessed behind a proxy; CI uses a stubbed LLM; the real-model eval is a separate nightly job.
- Supersedes the LangGraph naming in the roadmap/playbook and the M3 specs for the orchestration layer.

## Revisit trigger
Reconsider an agent framework only if orchestration genuinely outgrows a simple state machine (dynamic
multi-agent branching, or durable long-horizon execution beyond what DB-persisted pending-state handles).
Even then, the safety-critical validator + HITL gate stay in-house and never move into the framework.
