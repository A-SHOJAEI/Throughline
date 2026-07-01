"""Property: no calendar-day leakage. Over randomized workweek masks, start dates, and gaps, the public
working-day helpers obey their invariants, reduce to calendar arithmetic on a continuous calendar, and
round-trip through add_working_days. RED until the helpers exist.
"""
from __future__ import annotations

import datetime as dt

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from _wt import cal_stub

from scheduling_platform import cpm

pytestmark = pytest.mark.property

_masks = st.lists(st.booleans(), min_size=7, max_size=7).filter(any)   # at least one working weekday
_dates = st.dates(min_value=dt.date(2025, 1, 1), max_value=dt.date(2027, 12, 31))


@given(mask=_masks, start=_dates, gap=st.integers(min_value=0, max_value=120))
@settings(max_examples=200, deadline=None)
def test_working_days_between_is_bounded_and_signed_consistent(mask, start, gap):
    cal = cal_stub(mask)
    end = start + dt.timedelta(days=gap)
    wb = cpm.working_days_between(cal, start, end)
    assert 0 <= wb <= gap                                   # never exceeds calendar days, never negative
    assert cpm.signed_working_days_between(cal, end, start) == -wb   # antisymmetric
    assert cpm.working_days_between(cal, end, start) == 0    # zero when b <= a


@given(start=_dates, gap=st.integers(min_value=0, max_value=120))
@settings(max_examples=100, deadline=None)
def test_continuous_calendar_reduces_to_calendar_days(start, gap):
    cal = cal_stub([True] * 7)
    end = start + dt.timedelta(days=gap)
    assert cpm.working_days_between(cal, start, end) == gap


@given(mask=_masks, start=_dates, n=st.integers(min_value=0, max_value=60))
@settings(max_examples=150, deadline=None)
def test_add_then_count_round_trips(mask, start, n):
    cal = cal_stub(mask)
    base = cpm.add_working_days(cal, start, 0)              # n==0 is identity (start may be non-working)
    landed = cpm.add_working_days(cal, base, n)
    # moving n working days forward is exactly n working-day steps away.
    assert cpm.working_days_between(cal, base, landed) == n
