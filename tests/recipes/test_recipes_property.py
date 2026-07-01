"""Property invariants (Hypothesis + enumeration): every generated network is a valid DAG, passes
the DCMA-14 structural checks, and is RCPSP-feasible; the scenario count equals the product of
parameter cardinalities; warm-started solves match cold solves' objective. RED until recipes exists.
"""
from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from _recipes import sample_elements, sample_recipe
from scheduling_platform import recipes

pytestmark = pytest.mark.property


def test_scenario_count_equals_product_of_cardinalities():
    assert len(recipes.enumerate_scenarios(sample_recipe())) == 2 * 2  # crew x zone_order


def test_every_enumerated_scenario_is_valid_and_feasible():
    recipe, elements = sample_recipe(), sample_elements()
    scenarios = recipes.enumerate_scenarios(recipe)
    assert scenarios
    for sc in scenarios:
        net = recipes.instantiate(recipe, elements, sc)
        assert recipes.validate(net).ok, sc.params      # valid DAG + DCMA-14 structural checks
        assert recipes.solve(net, time_limit_s=10.0).feasible


def test_warm_start_matches_cold_objective():
    recipe, elements = sample_recipe(), sample_elements()
    scenarios = recipes.enumerate_scenarios(recipe)
    seed_sched = recipes.solve(recipes.instantiate(recipe, elements, scenarios[0]), time_limit_s=10.0)
    target = recipes.instantiate(recipe, elements, scenarios[1])
    cold = recipes.solve(target, time_limit_s=10.0)
    warm = recipes.solve(target, warm_start=seed_sched, time_limit_s=10.0)
    assert warm.makespan == cold.makespan  # the warm start speeds search, not the optimum


@settings(max_examples=20, deadline=None)
@given(qa=st.integers(1, 20), qb=st.integers(1, 20), crew=st.integers(1, 4))
def test_generated_network_is_always_valid_and_feasible(qa, qb, crew):
    net = recipes.instantiate(
        sample_recipe(), (recipes.Element("A", qa), recipes.Element("B", qb)),
        recipes.Scenario({"crew": crew, "zone_order": ("A", "B")}),
    )
    assert recipes.validate(net).ok
    assert recipes.solve(net, time_limit_s=10.0).feasible
