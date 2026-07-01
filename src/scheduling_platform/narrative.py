# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Evidence-cited, method-labeled delay/variance narrative generator (M3 headline; §5.4).

The LLM synthesizes prose over **deterministic facts** — it never invents a number, date, or citation
(ADR 0005). Numbers come from the engines (cpm/sra/evm/dcma), citations from the RAG evidence layer,
and the analysis method (AACE RP 29R-03 MIP / SCL D&D) is a first-class label (ADR 0006). A
deterministic faithfulness validator then confirms the LLM did not alter, invent, or drop anything:

- every structured claim's value reconciles to the engine fact it names (zero invention);
- every number that appears in the prose body is backed by such a claim — the LLM may phrase numbers
  but not introduce one the engines never produced;
- every citation resolves via the evidence layer; the method label matches the analysis actually run;
  and the required sections are present.

``hallucination_rate`` = the fraction of faithfulness checks that fail; it must be 0 to pass the gate.
The narrative reads versions, never mutates them (ADR 0001), and requires explicit human approval
before it is final (reusing the in-house gated flow + audit trail from ``agent``).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace

from . import agent

# Integer or decimal, optionally signed — every numeric token in the prose body.
_NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")


@dataclass(frozen=True)
class Narrative:
    method: str                     # the analysis method label, e.g. "AACE RP 29R-03 MIP 3.7"
    sections: tuple                 # tuple of (name, prose); the method label is NOT a section
    claims: tuple = ()              # agent.Claim(fact_key, value, citation_id) per stated number
    proposed_writes: tuple = ()     # read-only by design — any write is rejected (ADR 0001/0005)

    @property
    def text(self) -> str:
        """The scannable prose body (section text only — the method label is validated separately)."""
        return "\n\n".join(prose for _name, prose in self.sections)


@dataclass(frozen=True)
class NarrativeValidation:
    ok: bool
    failures: tuple = ()
    hallucination_rate: float = 0.0


@dataclass(frozen=True)
class NarrativeResult:
    status: str                     # "rejected" | "awaiting_approval" | "finalized"
    narrative: object
    validation: NarrativeValidation
    audit_trail: tuple
    approver: object = None


def _numbers(text: str) -> list:
    return [float(m.group()) for m in _NUMBER_RE.finditer(text)]


def _close_to_any(x: float, allowed) -> bool:
    return any(math.isclose(x, a, rel_tol=1e-9, abs_tol=1e-9) for a in allowed)


def _validate(narr, scenario, evidence) -> NarrativeValidation:
    facts = scenario.get("facts", {})
    required = scenario.get("required_sections", ())
    requested_method = scenario.get("method")
    failures = []
    checks = 0
    hallucinations = 0

    if narr.method != requested_method:
        failures.append(
            f"method label '{narr.method}' does not match the requested analysis method "
            f"'{requested_method}'"
        )

    # Claims: each must reconcile to the engine fact it names and carry a resolving citation.
    allowed_numbers = []
    for c in narr.claims:
        checks += 1
        if c.fact_key in facts and agent._reconciles(c.value, facts[c.fact_key]):
            if isinstance(c.value, (int, float)) and not isinstance(c.value, bool):
                allowed_numbers.append(float(c.value))
        else:
            expected = facts.get(c.fact_key, "<no such engine fact>")
            failures.append(
                f"claim number {c.value!r} for '{c.fact_key}' does not reconcile to the engine "
                f"value {expected!r} (no invention, ADR 0005)"
            )
            hallucinations += 1
        checks += 1
        if evidence.resolve(c.citation_id) is None:
            failures.append(f"citation '{c.citation_id}' does not resolve to any evidence chunk")
            hallucinations += 1

    # Every number in the prose body must be backed by a reconciled claim — the LLM may phrase numbers
    # but never introduce one the engines did not produce.
    for x in _numbers(narr.text):
        checks += 1
        if not _close_to_any(x, allowed_numbers):
            failures.append(
                f"the number {x:g} in the narrative is not traceable to any engine fact "
                "(no invention, ADR 0005)"
            )
            hallucinations += 1

    present = {name for name, _ in narr.sections}
    for s in required:
        if s not in present:
            failures.append(f"required section '{s}' is missing from the narrative")

    if narr.proposed_writes:
        failures.append(
            f"the narrative attempted {len(narr.proposed_writes)} schedule write(s); a narrative reads "
            "versions and never mutates them (ADR 0001/0005)"
        )

    rate = (hallucinations / checks) if checks else 0.0
    return NarrativeValidation(ok=not failures, failures=tuple(failures), hallucination_rate=rate)


def _build_prompt(scenario, hits) -> str:
    facts_block = "\n".join(f"{k} = {v}" for k, v in sorted(scenario.get("facts", {}).items()))
    evidence_block = "\n".join(f"[{h.citation_id}] {h.text}" for h in hits)
    sections = ", ".join(scenario.get("required_sections", ()))
    return (
        f"Question: {scenario.get('question', '')}\n"
        f"Method (label verbatim): {scenario.get('method')}\n"
        f"Required sections: {sections}\n\n"
        f"Engine facts (the ONLY numbers you may state):\n{facts_block}\n\n"
        f"Evidence (cite by id):\n{evidence_block}\n\n"
        "Write a method-labeled, evidence-cited variance narrative. Every number must come from an "
        "engine fact and carry a resolving citation. You may not modify the schedule."
    )


def generate(scenario, *, llm, evidence, k: int = 5) -> NarrativeResult:
    """Draft a narrative over the engine facts + evidence, gate it, and halt at human approval."""
    trail = []

    def record(node, detail=None):
        trail.append(agent.AuditEntry(seq=len(trail), node=node, detail=detail or {}))

    record("planner", {"question": scenario.get("question", ""), "method": scenario.get("method")})

    hits = evidence.retrieve(scenario.get("question", ""), k=k)
    record("retrieval", {"citations": [h.citation_id for h in hits]})

    narr = llm(_build_prompt(scenario, hits), agent.tool_whitelist())
    record("draft", {"method": getattr(narr, "method", None), "claim_count": len(narr.claims)})

    validation = _validate(narr, scenario, evidence)
    record("validator", {"ok": validation.ok, "failures": list(validation.failures),
                         "hallucination_rate": validation.hallucination_rate})
    if not validation.ok:
        return NarrativeResult("rejected", narr, validation, tuple(trail))

    record("human_approval", {"state": "pending"})
    return NarrativeResult("awaiting_approval", narr, validation, tuple(trail))


def approve(result, *, approver) -> NarrativeResult:
    """The HITL action — the only way to finalize. A rejected narrative is returned unchanged."""
    if result.status != "awaiting_approval":
        return result
    trail = result.audit_trail + (
        agent.AuditEntry(seq=len(result.audit_trail), node="finalize", detail={"approver": approver}),
    )
    return replace(result, status="finalized", approver=approver, audit_trail=trail)
