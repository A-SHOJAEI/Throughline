"""Golden: for a fixed scenario + recorded LLM output, the narrative's asserted facts + citations
equal the expected set; a tampered fixture (a wrong number) is rejected. RED until narrative exists.
"""
from __future__ import annotations

import pytest

from _narrative import SCENARIO, evidence, good_narrative, stub, tampered_narrative
from scheduling_platform import narrative

pytestmark = pytest.mark.golden


def test_recorded_narrative_yields_expected_facts_and_citations():
    ev = evidence()
    res = narrative.generate(SCENARIO, llm=stub(good_narrative()), evidence=ev)
    assert res.status == "awaiting_approval"
    facts_cited = {(c.fact_key, c.value) for c in res.narrative.claims}
    assert facts_cited == {
        ("delay_days", 12), ("spi_t", 0.86), ("pct_complete", 47), ("float_consumed_days", 5),
    }
    assert all(ev.resolve(c.citation_id) is not None for c in res.narrative.claims)
    assert res.narrative.method == "AACE RP 29R-03 MIP 3.7"


def test_tampered_fixture_is_rejected_by_the_validator():
    res = narrative.generate(SCENARIO, llm=stub(tampered_narrative()), evidence=evidence())
    assert res.status == "rejected"
    assert not res.validation.ok
