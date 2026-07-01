"""CPLI must be computed in WORKING days (DCMA-14 §12), not calendar days. The same chain on a
continuous vs a 5-day calendar — with a deadline set the same number of WORKING days early — must yield
the SAME CPLI (it is unit-consistent in working time). The calendar-day formula would not. RED until the
public calendar helpers exist and dcma consumes them.
"""
from __future__ import annotations

import pytest

from _wt import CONTINUOUS, FIVE_DAY, chain

from scheduling_platform import cpm, dcma

pytestmark = pytest.mark.golden


def _cpli(project, calendar, *, wd_early=2):
    natural_finish = cpm.compute(project).project_finish
    deadline = cpm.add_working_days(calendar, natural_finish, -wd_early)   # `wd_early` working days late
    return dcma.assess(project, deadline=deadline).checks["cpli"].value


def test_cpli_is_calendar_invariant_in_working_time():
    p5, c5 = chain(FIVE_DAY)
    pc, cc = chain(CONTINUOUS)
    cpli_5day = _cpli(p5, c5)
    cpli_cont = _cpli(pc, cc)
    assert cpli_5day == pytest.approx(cpli_cont)        # equal in working time (the gate)
    assert cpli_5day < 1.0                              # the imposed deadline really drove it negative

    # discrimination: the 5-day project's calendar-day span exceeds its working-day span, so the OLD
    # calendar-day CPLI would differ from the continuous one — this test would fail under the bug.
    res5 = cpm.compute(p5)
    es5 = min(res5.early[a.id][0] for a in p5.activities)
    cal_span = (res5.project_finish - es5).days
    wd_span = cpm.working_days_between(c5, es5, res5.project_finish)
    assert wd_span < cal_span


def test_cpli_matches_the_working_day_formula():
    # Pin dcma to CPLI = (CPL_wd + CP_float) / CPL_wd with CPL measured by the public working-day helper.
    p5, c5 = chain(FIVE_DAY)
    res = cpm.compute(p5)
    es = min(res.early[a.id][0] for a in p5.activities)
    cpl_wd = cpm.working_days_between(c5, es, res.project_finish)
    deadline = cpm.add_working_days(c5, res.project_finish, -2)   # 2 working days late → CP float = -2
    cpli = dcma.assess(p5, deadline=deadline).checks["cpli"].value
    assert cpli == pytest.approx((cpl_wd - 2) / cpl_wd)
