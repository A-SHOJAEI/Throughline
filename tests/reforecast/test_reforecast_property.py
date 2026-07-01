"""Property: remaining duration is monotonic in %C; incremental Monte Carlo == full recompute within
tolerance; only changed-posterior activities are resampled (unchanged observations skip recompute).
RED until scheduling_platform.reforecast exists.
"""
from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from _reforecast import chain, prior
from scheduling_platform import reforecast

pytestmark = pytest.mark.property


@settings(max_examples=50, deadline=None)
@given(d=st.floats(min_value=1, max_value=100), a=st.floats(min_value=0, max_value=0.99),
       b=st.floats(min_value=0, max_value=0.99))
def test_remaining_duration_is_monotonic_in_percent_complete(d, a, b):
    lo, hi = min(a, b), max(a, b)
    assert reforecast.remaining_duration(d, hi) <= reforecast.remaining_duration(d, lo) + 1e-9


def test_incremental_equals_full_recompute():
    project, _ = chain(4, 10)
    a1 = {"A": {"pct": 1.0, "actual": 13}}
    first = reforecast.reforecast(project, a1, prior=prior(), seed=0)
    a2 = {**a1, "B": {"pct": 1.0, "actual": 13}}
    incremental = reforecast.reforecast(project, a2, prior=prior(), prev=first, seed=0)
    full = reforecast.reforecast(project, a2, prior=prior(), seed=0)
    assert incremental.percentiles["p50"] == pytest.approx(full.percentiles["p50"])


def test_unchanged_observations_skip_the_resample():
    project, _ = chain(4, 10)
    a1 = {"A": {"pct": 1.0, "actual": 13}}
    first = reforecast.reforecast(project, a1, prior=prior(), seed=0)
    again = reforecast.reforecast(project, a1, prior=prior(), prev=first, seed=0)
    assert again.resampled is False               # nothing moved → cache hit, no recompute
    assert again.percentiles == first.percentiles


def test_only_changed_activities_are_flagged():
    project, _ = chain(4, 10)
    first = reforecast.reforecast(project, {"A": {"pct": 1.0, "actual": 13}}, prior=prior(), seed=0)
    second = reforecast.reforecast(
        project, {"A": {"pct": 1.0, "actual": 13}, "B": {"pct": 1.0, "actual": 13}},
        prior=prior(), prev=first, seed=0)
    assert "B" in second.changed_activities       # newly completed → moved
    assert "A" not in second.changed_activities   # already a known point mass → unchanged
