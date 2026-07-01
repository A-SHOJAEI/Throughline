"""In-memory canonical networks + date helpers for the CPM tests.

Builds canonical Projects without a DB (explicit UUIDs). No application import beyond the models,
so this module stays importable while the kernel does not yet exist.
"""
from __future__ import annotations

import datetime as dt
import uuid

from scheduling_platform import models as M

CONTINUOUS = [True] * 7  # every weekday a working day -> ES/EF arithmetic is plain day-counting
FIVE_DAY = [True] * 5 + [False] * 2  # Mon-Fri working, Sat/Sun off
EPOCH = dt.date(2026, 6, 1)  # a Monday; default project start (data date)


def day(offset: int) -> dt.date:
    """Calendar date `offset` days after EPOCH (for CONTINUOUS-calendar oracles)."""
    return EPOCH + dt.timedelta(days=offset)


def build_network(
    activities,
    relationships,
    *,
    mask=CONTINUOUS,
    exceptions=None,
    data_date=EPOCH,
    name="cpm",
):
    """activities: list of (code, duration_days). relationships: list of
    (pred_code, succ_code, RelationshipType, lag_days). One shared calendar."""
    project = M.Project(id=uuid.uuid4(), name=name, data_date=data_date, status="test")
    cal = M.Calendar(
        id=uuid.uuid4(), project=project, name="cal",
        workweek_mask=list(mask), exceptions=list(exceptions or []),
    )
    by_code = {}
    for code, dur in activities:
        by_code[code] = M.Activity(
            id=uuid.uuid4(), project=project, source_code=code, name=code,
            duration_days=dur, calendar=cal,
        )
    for pred, succ, rtype, lag in relationships:
        M.Relationship(
            id=uuid.uuid4(), project=project, predecessor=by_code[pred],
            successor=by_code[succ], type=rtype, lag_days=lag, calendar=cal,
        )
    return project, by_code


def id_to_code(by_code):
    """{activity_id: source_code} — translate kernel output (keyed by id) back to codes."""
    return {a.id: c for c, a in by_code.items()}
