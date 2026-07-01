"""Synthetic ground-truth fixtures for the continuous re-forecast loop: a simple FS chain whose true
as-built durations overrun the baseline by a known factor, so the reforecaster's P50 must converge to
the known finish. Offline + deterministic."""
from __future__ import annotations

import datetime as dt
import uuid

from scheduling_platform import bayes
from scheduling_platform import models as M
from scheduling_platform.models.enums import RelationshipType

EPOCH = dt.date(2026, 6, 1)


def chain(n=4, dur=10):
    """A→B→…  FS chain of `n` activities, baseline `dur` working days each (continuous calendar →
    baseline finish offset = n·dur)."""
    p = M.Project(id=uuid.uuid4(), name="chain", data_date=EPOCH, status="active")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=[True] * 7, exceptions=[])
    codes = [chr(ord("A") + i) for i in range(n)]
    prev = None
    for c in codes:
        a = M.Activity(id=uuid.uuid4(), project=p, source_code=c, name=c, duration_days=dur, calendar=cal)
        if prev is not None:
            M.Relationship(id=uuid.uuid4(), project=p, predecessor=prev, successor=a,
                           type=RelationshipType.FS, lag_days=0, calendar=cal)
        prev = a
    return p, codes


def prior():
    # NIG on activity-class duration, centered on the baseline (10 wd), modest confidence.
    return bayes.NIG(mu=10.0, kappa=1.0, alpha=3.0, beta=20.0)
