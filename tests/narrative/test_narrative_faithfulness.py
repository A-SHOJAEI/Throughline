"""Contract / faithfulness (the M3 headline, gated): every number in the generated narrative
reconciles to a deterministic engine value (zero invention), every citation resolves, the named
method matches the analysis run, required sections are present, and the hallucination rate is 0. A
tampered number is rejected. RED until scheduling_platform.narrative exists.
"""
from __future__ import annotations

import pytest

from _narrative import (
    SCENARIO, evidence, good_narrative, missing_section_narrative, stub,
    tampered_narrative, unresolved_citation_narrative, wrong_method_narrative,
)
from scheduling_platform import narrative

pytestmark = pytest.mark.contract


def test_faithful_narrative_passes_with_zero_hallucination():
    ev = evidence()
    res = narrative.generate(SCENARIO, llm=stub(good_narrative()), evidence=ev)
    assert res.status == "awaiting_approval"
    assert res.validation.ok
    assert res.validation.hallucination_rate == 0
    # every claimed number traces to an engine fact; every citation resolves
    for c in res.narrative.claims:
        assert c.value == SCENARIO["facts"][c.fact_key]
        assert ev.resolve(c.citation_id) is not None
    # method label matches the analysis run; required sections present
    assert res.narrative.method == SCENARIO["method"]
    assert set(SCENARIO["required_sections"]) <= {name for name, _ in res.narrative.sections}


def test_tampered_number_in_prose_is_rejected():
    res = narrative.generate(SCENARIO, llm=stub(tampered_narrative()), evidence=evidence())
    assert res.status == "rejected"
    assert not res.validation.ok
    assert res.validation.hallucination_rate > 0
    assert any("trace" in f.lower() or "number" in f.lower() for f in res.validation.failures)


def test_unresolved_citation_is_rejected():
    res = narrative.generate(SCENARIO, llm=stub(unresolved_citation_narrative()), evidence=evidence())
    assert res.status == "rejected"
    assert any("citation" in f.lower() for f in res.validation.failures)


def test_wrong_method_label_is_rejected():
    res = narrative.generate(SCENARIO, llm=stub(wrong_method_narrative()), evidence=evidence())
    assert res.status == "rejected"
    assert any("method" in f.lower() for f in res.validation.failures)


def test_missing_required_section_is_rejected():
    res = narrative.generate(SCENARIO, llm=stub(missing_section_narrative()), evidence=evidence())
    assert res.status == "rejected"
    assert any("section" in f.lower() for f in res.validation.failures)
