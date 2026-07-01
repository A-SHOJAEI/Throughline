"""Golden: a recipe applied to a known element set yields the expected activities, logic, and
resource demands; duration scales with quantity and crew. RED until scheduling_platform.recipes.
"""
from __future__ import annotations

import pytest

from _recipes import sample_elements, sample_recipe
from scheduling_platform import recipes

pytestmark = pytest.mark.golden


def test_instantiation_produces_expected_activities_logic_resources():
    net = recipes.instantiate(sample_recipe(), sample_elements(),
                              recipes.Scenario({"crew": 2, "zone_order": ("A", "B")}))
    acts = {a.source_code: a for a in net.project.activities}
    assert set(acts) == {"pour-A", "cure-A", "pour-B", "cure-B"}
    assert acts["pour-A"].duration_days == 5  # round(10 * 1 / (2 crew * 1 productivity))
    assert acts["cure-A"].duration_days == 3  # fixed base duration
    assert acts["pour-B"].duration_days == 3  # round(6 / 2)

    rels = {(r.predecessor.source_code, r.successor.source_code) for r in net.project.relationships}
    assert ("pour-A", "cure-A") in rels      # task chain within an element
    assert ("pour-B", "cure-B") in rels
    assert ("cure-A", "pour-B") in rels       # zone ordering A -> B

    assert net.demands[acts["pour-A"].id] == (2,)   # demand = crew
    assert net.capacities == (2,)                    # crew capacity = crew count


def test_duration_scales_with_quantity_and_crew():
    recipe = sample_recipe()
    one = recipes.instantiate(recipe, (recipes.Element("A", quantity=12),),
                              recipes.Scenario({"crew": 1, "zone_order": ("A",)}))
    two = recipes.instantiate(recipe, (recipes.Element("A", quantity=12),),
                              recipes.Scenario({"crew": 2, "zone_order": ("A",)}))
    d1 = {a.source_code: a.duration_days for a in one.project.activities}
    d2 = {a.source_code: a.duration_days for a in two.project.activities}
    assert d1["pour-A"] == 12   # 12 / 1 crew
    assert d2["pour-A"] == 6    # 12 / 2 crew — halves
