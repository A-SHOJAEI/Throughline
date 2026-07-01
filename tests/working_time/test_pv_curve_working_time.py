"""The planned-value / EVM S-curve must be indexed by WORKING-day period from the data date — credit
must not accrue across non-working days, and the period count must equal the working-day span. The same
chain on a continuous vs a 5-day calendar must produce the same number of periods and the same total.
RED until api._planned_value_curve periodizes in working time.
"""
from __future__ import annotations

import pytest

from _wt import CONTINUOUS, FIVE_DAY, chain, chain_mixed

from scheduling_platform import api, cpm

pytestmark = pytest.mark.golden


def test_pv_curve_periodizes_in_working_days():
    p5, _c5 = chain(FIVE_DAY)
    pc, _cc = chain(CONTINUOUS)
    curve_5day = api._planned_value_curve(p5)
    curve_cont = api._planned_value_curve(pc)

    # same working-day span → same number of working-day periods (the OLD calendar-day curve would be
    # longer for the 5-day calendar, so this equality fails under the bug).
    assert len(curve_5day) == len(curve_cont)

    # weekends are not periods: fewer periods than the calendar-day span to the finish.
    res5 = cpm.compute(p5)
    cal_days = (res5.project_finish - p5.data_date).days
    assert len(curve_5day) - 1 < cal_days

    # monotonic non-decreasing and reaches the same total budget (Σ durations = 10).
    assert all(curve_5day[i] <= curve_5day[i + 1] + 1e-9 for i in range(len(curve_5day) - 1))
    assert curve_5day[-1] == pytest.approx(curve_cont[-1])
    assert curve_5day[-1] == pytest.approx(sum(a.duration_days for a in p5.activities))


def test_pv_curve_phases_every_activity_on_one_axis_multi_calendar():
    # The period axis and each activity's earning window must share ONE calendar (the project axis).
    # The project calendar is continuous and A1 runs on a 5-day calendar: A1 must begin earning at its
    # real ES placed on the PROJECT axis, not earlier (which is what happens if A1's window is measured
    # on its own shorter 5-day axis). a0 finishes first; until A1's project-axis start the curve must sit
    # flat at A0's budget.
    p, c7, _c5 = chain_mixed()
    res = cpm.compute(p)
    a0, a1 = p.activities
    a0_budget = a0.duration_days
    a1_start = cpm.working_days_between(c7, p.data_date, res.early[a1.id][0])   # A1 ES on the project axis
    curve = api._planned_value_curve(p)
    assert curve[a1_start] == pytest.approx(a0_budget)       # only A0 earned at A1's start (fails if A1 phased on c5)
    assert curve[a1_start - 1] == pytest.approx(a0_budget)   # flat plateau across the gap (no early A1 credit)
    assert curve[a1_start + 1] > a0_budget                   # A1 begins earning just after its real start
    assert curve[-1] == pytest.approx(a0_budget + a1.duration_days)   # reaches the full budget
