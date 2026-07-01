"""Real-model evaluation harness for the narrative generator (M3 Step 7) — nightly, NON-CI-gating.

A ~200-task synthetic gold set + an eval runner that scores any LLM (the real model nightly; a stub in
CI) on faithfulness, hallucination rate, and human-preference. The runner reuses the deterministic
faithfulness validator (scheduling_platform.narrative), so the metric is exactly the gated contract:
faithfulness = fraction of tasks whose narrative passes the gate; hallucination_rate = mean per-task
hallucination rate. Human-preference is populated from human annotations during nightly triage (None
when unannotated).

The harness LOGIC is verified offline against faithful + adversarial stubs (so a regression in the
runner is caught in CI). The real-model arm is obtained via `proxy_model_llm()`, which skips cleanly
unless a model proxy is configured — so CI never depends on a network model, while the nightly job
sets the proxy env and exercises the frontier model.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from _narrative import stub
from scheduling_platform import agent, narrative, rag

METHOD = "AACE RP 29R-03 MIP 3.7"
REQUIRED = ("summary", "delay_analysis", "evidence")


def evidence():
    docs = (
        rag.Document(id="rfi-017", timestamp="2026-03-14",
                     text="The Zone A concrete pour was delayed pending rebar inspection."),
        rag.Document(id="daily-0312", timestamp="2026-03-12",
                     text="No concrete was delivered because of the rebar inspection hold."),
    )
    return rag.build_index(docs, seed=0)


EVIDENCE = evidence()
_CID = EVIDENCE.chunks[0].citation_id


def gold_tasks(n: int = 200) -> list:
    """A deterministic synthetic gold set: each task is a scenario with engine facts whose ground
    truth is known by construction (so faithfulness is objectively scorable)."""
    tasks = []
    for i in range(n):
        facts = {
            "delay_days": 1 + (i % 60),
            "float_consumed_days": i % 15,
            "pct_complete": 1 + (i % 99),
        }
        tasks.append({
            "question": "Why is the project late and by how much?",
            "method": METHOD,
            "facts": facts,
            "required_sections": REQUIRED,
        })
    return tasks


def faithful_narrative(task):
    """A 'perfect model' output: prose states only the task's engine facts, each cited + claimed."""
    f = task["facts"]
    return narrative.Narrative(
        method=task["method"],
        sections=(
            ("summary", f"The project is {f['delay_days']} days behind at {f['pct_complete']}% complete."),
            ("delay_analysis", f"The pour consumed {f['float_consumed_days']} days of critical float."),
            ("evidence", "Documented in the RFI and the daily log."),
        ),
        claims=(
            agent.Claim(fact_key="delay_days", value=f["delay_days"], citation_id=_CID),
            agent.Claim(fact_key="pct_complete", value=f["pct_complete"], citation_id=_CID),
            agent.Claim(fact_key="float_consumed_days", value=f["float_consumed_days"], citation_id=_CID),
        ),
    )


def adversarial_narrative(task):
    """An unfaithful output: the summary states a delay the engines never produced."""
    f = task["facts"]
    base = faithful_narrative(task)
    sections = (("summary", f"The project is {f['delay_days'] + 1000} days behind."),) + base.sections[1:]
    return narrative.Narrative(method=base.method, sections=sections, claims=base.claims)


@dataclass(frozen=True)
class EvalReport:
    n: int
    faithfulness: float          # fraction of tasks whose narrative passed the gate
    hallucination_rate: float    # mean per-task hallucination rate
    preference: object = None    # mean human-preference score (None until annotated in triage)


def run_eval(tasks, *, llm_for, evidence, human_scores=None) -> EvalReport:
    """Score `llm_for(task)` over the gold set. `llm_for` maps a task to the LLM callable to use
    (a per-task stub offline; the single real-model client nightly)."""
    n = 0
    passed = 0
    halluc_sum = 0.0
    for task in tasks:
        res = narrative.generate(task, llm=llm_for(task), evidence=evidence)
        n += 1
        if res.validation.ok:
            passed += 1
        halluc_sum += res.validation.hallucination_rate
    pref = (sum(human_scores) / len(human_scores)) if human_scores else None
    return EvalReport(n=n, faithfulness=(passed / n if n else 0.0),
                      hallucination_rate=(halluc_sum / n if n else 0.0), preference=pref)


def faithful_llm_for(task):
    return stub(faithful_narrative(task))


def adversarial_llm_for(task):
    return stub(adversarial_narrative(task))


def proxy_model_llm():
    """The real-model arm: an LLM callable hitting the frontier model behind the proxy (ADR 0005).
    Skips unless a proxy is configured, so CI never depends on a network model — the nightly job sets
    NARRATIVE_EVAL_MODEL (+ the proxy client) and exercises the real model."""
    import pytest

    endpoint = os.environ.get("NARRATIVE_EVAL_MODEL")
    if not endpoint:
        pytest.skip("real-model eval is nightly-only: set NARRATIVE_EVAL_MODEL + proxy client to run")
    raise NotImplementedError(  # pragma: no cover - wired by the nightly job, not in CI
        "wire the configured proxy client here: prompt -> structured narrative.Narrative"
    )
