"""Contract: forecast-only (re-baseline needs N approvals); the auto-narrative passes the M3
faithfulness validator + HITL (never auto-finalized); a schedule deviation emits a BCF-style Issue.
RED until scheduling_platform.reforecast exists.
"""
from __future__ import annotations

import pytest

from _reforecast import chain, prior
from scheduling_platform import agent, narrative, rag, reforecast

pytestmark = pytest.mark.contract


def test_rebaseline_requires_n_approvals():
    project, _ = chain(3, 10)
    with pytest.raises(reforecast.ReBaselineRequiresApproval):
        reforecast.rebaseline(project, approvals=["alice"], required=2)
    record = reforecast.rebaseline(project, approvals=["alice", "bob"], required=2)
    assert record["approvals"] == ["alice", "bob"] and record["governed"] is True


def test_auto_narrative_is_gated_through_the_m3_validator():
    project, codes = chain(4, 10)
    res = reforecast.reforecast(project, {c: {"pct": 1.0, "actual": 15} for c in codes},
                                prior=prior(), seed=0)   # big overrun → a slip to narrate
    slip = round(res.percentiles["p80"] - 40)            # vs baseline finish offset 40
    ev = rag.build_index((rag.Document(id="cap-1", timestamp="2026-07-01",
                          text="Field capture shows the structural frame behind plan."),), seed=0)
    cid = ev.chunks[0].citation_id

    def llm(_prompt, _tools):
        return narrative.Narrative(
            method="AACE RP 29R-03 MIP 3.7",
            sections=(("summary", f"The forecast finish slipped {slip} working days against the baseline."),
                      ("cause", "Sustained productivity below plan on the structural frame."),
                      ("evidence", "Per the latest field capture.")),
            claims=(agent.Claim(fact_key="p80_slip_wd", value=slip, citation_id=cid),),
        )

    narr = reforecast.auto_narrative(project, res, baseline_finish_offset=40, evidence=ev, llm=llm)
    # gated: it went through the M3 faithfulness validator and halts at human approval — NOT finalized
    assert narr.status == "awaiting_approval"
    assert narr.validation.ok and narr.validation.hallucination_rate == 0


def test_schedule_deviation_emits_a_bcf_issue():
    project, codes = chain(4, 10)
    res = reforecast.reforecast(project, {c: {"pct": 1.0, "actual": 15} for c in codes},
                                prior=prior(), seed=0)
    issues = reforecast.deviation_issues(res, baseline_finish_offset=40, threshold_wd=5)
    assert issues and issues[0]["kind"] == "schedule-deviation"
    assert issues[0]["slip_wd"] >= 5


def test_no_deviation_no_issue_when_within_threshold():
    project, codes = chain(4, 10)
    res = reforecast.reforecast(project, {c: {"pct": 1.0, "actual": 10} for c in codes},
                                prior=prior(), seed=0)   # on plan
    assert reforecast.deviation_issues(res, baseline_finish_offset=40, threshold_wd=5) == []
