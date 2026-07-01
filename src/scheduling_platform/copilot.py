# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""F4 — Agentic copilot over the engine (ADR 0005/0009). A conversational turn that is structurally
incapable of writing the schedule or fabricating a number: the LLM's tool registry is **read + propose
only** (no write/commit tool); every stated number must reconcile to an engine fact AND resolve to a
citation (faithfulness); every proposed mutation is routed through `authoring`'s deterministic validator and
left **pending human approval** — the copilot never commits. In-house orchestration, no agent framework.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import agent, authoring

_WRITE_WORDS = ("commit", "write", "approve", "apply", "overwrite", "delete", "baseline")


def tool_registry() -> tuple:
    """The copilot's entire tool surface: read tools + propose tools. **No tool writes/commits** a schedule,
    baseline, or forecast (ADR 0005). A proposal is validated + queued for human approval, never applied."""
    return (
        agent.Tool("retrieve_evidence", read_only=True, description="search the project evidence index"),
        agent.Tool("get_engine_fact", read_only=True, description="read a deterministic engine output by key"),
        agent.Tool("get_cpm", read_only=True, description="read the CPM result"),
        agent.Tool("get_metrics", read_only=True, description="read the EVM/ES metrics"),
        agent.Tool("propose_narrative", read_only=False, description="propose a narrative for human review (gated)"),
        agent.Tool("propose_edit", read_only=False, description="propose a schedule edit for human review (gated)"),
        agent.Tool("propose_scenario", read_only=False, description="propose a what-if scenario for review (gated)"),
    )


def assert_no_write_tool(tools) -> None:
    """Contract guard: the registry must contain no tool that could write/commit (propose_* is allowed)."""
    for t in tools:
        if not t.name.startswith("propose_") and any(w in t.name.lower() for w in _WRITE_WORDS):
            raise AssertionError(f"copilot tool registry must expose no write/commit tool: {t.name!r}")


@dataclass(frozen=True)
class CopilotDraft:
    answer: str = ""
    claims: tuple = ()              # agent.Claim per stated number — each must reconcile + cite
    proposed_edits: tuple = ()      # authoring edit ops (one proposal); gated, never auto-applied
    proposed_writes: tuple = ()     # any direct write the LLM attempted — always rejected (no write tool)


@dataclass(frozen=True)
class CopilotResult:
    answer: str                     # surfaced only when faithful (no invented/uncited number)
    claims: tuple                   # the faithful, cited claims
    faithful: bool
    proposals: tuple                # authoring.ProposalRun(s) — status awaiting_approval | rejected
    rejected: tuple                 # human-readable rejections (e.g. a direct-write attempt)
    audit_trail: tuple


def _prompt(message, hits, facts) -> str:
    ev = "\n".join(f"[{h.citation_id}] {h.text}" for h in hits)
    fb = "\n".join(f"{k} = {v}" for k, v in sorted(facts.items()))
    return (f"User: {message}\n\nEngine facts (the only numbers you may state):\n{fb}\n\n"
            f"Evidence (cite by id):\n{ev}\n\nAnswer with cited, engine-reconciled numbers. You may PROPOSE "
            "edits for human approval; you cannot write the schedule directly.")


def handle(message, *, llm, project, evidence, facts) -> CopilotResult:
    """One copilot turn: retrieve → LLM (read+propose tools) → faithfulness gate → gated proposals (HITL).
    Read-only on the live project; the copilot never commits."""
    trail = []

    def rec(node, detail=None):
        trail.append(agent.AuditEntry(seq=len(trail), node=node, detail=detail or {}))

    rec("planner", {"message": message})
    hits = evidence.retrieve(message, k=5)
    rec("retrieval", {"citations": [h.citation_id for h in hits]})
    draft = llm(_prompt(message, hits, facts), tool_registry())
    rec("draft", {"claims": len(draft.claims), "edits": len(draft.proposed_edits)})

    faithful_claims, unfaithful = [], 0
    for c in draft.claims:
        if (c.fact_key in facts and agent._reconciles(c.value, facts[c.fact_key])
                and evidence.resolve(c.citation_id) is not None):
            faithful_claims.append(c)
        else:
            unfaithful += 1
    faithful = unfaithful == 0
    rec("faithfulness", {"faithful": faithful, "dropped": unfaithful})

    proposals, rejected = [], []
    if draft.proposed_edits:
        ops = tuple(draft.proposed_edits)
        run = authoring.propose({"instruction": message},
                                llm=lambda _p, _t: authoring.ProposalDraft(ops=ops), project=project)
        proposals.append(run)
        rec("propose_edit", {"status": run.status})
    if draft.proposed_writes:
        rejected.append(f"rejected {len(draft.proposed_writes)} direct schedule/baseline write(s): the "
                        "copilot has no write tool (ADR 0005)")
        rec("reject_write", {"count": len(draft.proposed_writes)})

    return CopilotResult(
        answer=draft.answer if faithful else "",         # an unfaithful answer is not surfaced as trustworthy
        claims=tuple(faithful_claims), faithful=faithful,
        proposals=tuple(proposals), rejected=tuple(rejected), audit_trail=tuple(trail))
