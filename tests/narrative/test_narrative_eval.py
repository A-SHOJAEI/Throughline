"""Real-model eval harness (M3 Step 7), nightly + non-CI-gating.

Two arms:
- offline harness verification (runs in CI, fast): the runner scores a faithful stub perfectly and
  detects an unfaithful one — so a regression in the eval logic itself is caught;
- the real-model nightly arm (`eval` + `slow`): builds the 200-task gold set and runs the frontier
  model behind the proxy, reporting metrics. It skips cleanly unless a proxy is configured, so CI is
  never gated on a network model.
"""
from __future__ import annotations

import pytest

from _eval import (
    EVIDENCE, adversarial_llm_for, faithful_llm_for, gold_tasks, proxy_model_llm, run_eval,
)


def test_gold_set_builds_two_hundred_tasks():
    tasks = gold_tasks(200)
    assert len(tasks) == 200
    assert all(set(t["facts"]) == {"delay_days", "float_consumed_days", "pct_complete"} for t in tasks)


@pytest.mark.contract
def test_harness_scores_a_faithful_model_perfectly():
    report = run_eval(gold_tasks(25), llm_for=faithful_llm_for, evidence=EVIDENCE)
    assert report.n == 25
    assert report.faithfulness == 1.0          # every faithful narrative passes the gate
    assert report.hallucination_rate == 0.0


@pytest.mark.contract
def test_harness_detects_an_unfaithful_model():
    report = run_eval(gold_tasks(25), llm_for=adversarial_llm_for, evidence=EVIDENCE)
    assert report.faithfulness < 1.0           # invented numbers are caught
    assert report.hallucination_rate > 0.0


@pytest.mark.contract
def test_human_preference_is_averaged_when_annotated():
    report = run_eval(gold_tasks(4), llm_for=faithful_llm_for, evidence=EVIDENCE,
                      human_scores=[1.0, 0.5, 1.0, 0.0])
    assert report.preference == pytest.approx(0.625)


@pytest.mark.eval
@pytest.mark.slow
def test_real_model_faithfulness_nightly():
    llm = proxy_model_llm()                     # skips unless a model proxy is configured
    tasks = gold_tasks(200)
    report = run_eval(tasks, llm_for=lambda _t: llm, evidence=EVIDENCE)
    # Non-gating: record the metrics; do not fail CI on model quality.
    print(f"[nightly eval] n={report.n} faithfulness={report.faithfulness:.3f} "
          f"hallucination_rate={report.hallucination_rate:.4f}")
    assert report.n == 200
