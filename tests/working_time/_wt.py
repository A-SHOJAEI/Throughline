"""Builders for the working-time (A5) tests: identical chains on a continuous vs a 5-day calendar,
so working-time-correct metrics must agree while calendar-day metrics would not."""
from __future__ import annotations

import datetime as dt
import uuid
from types import SimpleNamespace

from scheduling_platform import models as M

MON = dt.date(2026, 6, 1)                       # a project start
FIVE_DAY = [True, True, True, True, True, False, False]   # Mon..Fri work; Sat/Sun off (weekday Mon=0)
CONTINUOUS = [True] * 7
RT = M.RelationshipType


def chain(mask, *, n=2, dur=5, data_date=MON):
    p = M.Project(id=uuid.uuid4(), name="wt", data_date=data_date, status="test")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=list(mask), exceptions=[])
    prev = None
    for i in range(n):
        a = M.Activity(id=uuid.uuid4(), project=p, source_code=f"A{i}", name=f"A{i}",
                       duration_days=dur, calendar=cal)
        if prev is not None:
            M.Relationship(id=uuid.uuid4(), project=p, predecessor=prev, successor=a,
                           type=RT.FS, lag_days=0, calendar=cal)
        prev = a
    return p, cal


def chain_mixed(*, dur=5, data_date=MON):
    """A2-activity FS chain whose PROJECT calendar (calendars[0]) is continuous but whose second
    activity runs on a 5-day calendar — so the PV curve's period axis and the activity's own working
    span use *different* calendars. Exposes any axis mismatch in the time-phasing."""
    p = M.Project(id=uuid.uuid4(), name="wt-mixed", data_date=data_date, status="test")
    c7 = M.Calendar(id=uuid.uuid4(), project=p, name="c7", workweek_mask=CONTINUOUS, exceptions=[])
    c5 = M.Calendar(id=uuid.uuid4(), project=p, name="c5", workweek_mask=FIVE_DAY, exceptions=[])
    a0 = M.Activity(id=uuid.uuid4(), project=p, source_code="A0", name="A0", duration_days=dur, calendar=c7)
    a1 = M.Activity(id=uuid.uuid4(), project=p, source_code="A1", name="A1", duration_days=dur, calendar=c5)
    M.Relationship(id=uuid.uuid4(), project=p, predecessor=a0, successor=a1, type=RT.FS, lag_days=0, calendar=c7)
    return p, c7, c5


def cal_stub(mask, exceptions=None):
    """A minimal calendar-shaped object for the helper property tests (no DB)."""
    return SimpleNamespace(workweek_mask=list(mask), exceptions=list(exceptions or []))
