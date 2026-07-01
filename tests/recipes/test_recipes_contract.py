"""Contract: each generated activity carries provenance (recipe id + parameter set); a generated
schedule is a scenario artifact, never the authoritative baseline (ADR 0001). RED until recipes exists.
"""
from __future__ import annotations

import pytest

from _recipes import sample_elements, sample_recipe
from scheduling_platform import recipes

pytestmark = pytest.mark.contract


def test_generated_activities_carry_recipe_provenance():
    net = recipes.instantiate(sample_recipe(), sample_elements(),
                              recipes.Scenario({"crew": 1, "zone_order": ("A", "B")}))
    assert net.provenance["recipe"] == "concrete-pour"
    assert net.provenance["parameters"] == {"crew": 1, "zone_order": ("A", "B")}
    for a in net.project.activities:
        prov = net.activity_provenance[a.id]
        assert prov["recipe"] == "concrete-pour"
        assert prov["task"] in {"pour", "cure"}
        assert prov["element"] in {"A", "B"}


def test_generated_network_is_a_scenario_not_a_baseline():
    net = recipes.instantiate(sample_recipe(), sample_elements(),
                              recipes.Scenario({"crew": 1, "zone_order": ("A", "B")}))
    assert net.provenance["artifact"] == "scenario"  # ADR 0001 — never the authoritative baseline
