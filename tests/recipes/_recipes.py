"""A sample recipe + element set reused across the recipe tests."""
from __future__ import annotations

from scheduling_platform import recipes


def sample_recipe():
    # Per element: pour (duration scales with quantity/crew) -> cure (fixed 3 days); both use the crew.
    return recipes.Recipe(
        name="concrete-pour",
        tasks=(
            recipes.TaskTemplate(name="pour", base_duration=0, work_per_unit=1.0, resource="crew"),
            recipes.TaskTemplate(name="cure", base_duration=3, work_per_unit=0.0, resource="crew"),
        ),
        parameters={"crew": (1, 2), "zone_order": (("A", "B"), ("B", "A"))},
        productivity=1.0,
    )


def sample_elements():
    return (recipes.Element("A", quantity=10), recipes.Element("B", quantity=6))
