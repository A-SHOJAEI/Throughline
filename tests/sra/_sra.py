"""In-memory canonical networks for the Monte Carlo SRA tests (no DB; explicit UUIDs).

Mirrors tests/cpm/_cpm.py so the SRA tests stay self-contained.
"""
from __future__ import annotations

import datetime as dt
import uuid

from scheduling_platform import models as M

CONTINUOUS = [True] * 7
EPOCH = dt.date(2026, 6, 1)  # a Monday; default data date
RT = M.RelationshipType


def day(offset: int) -> dt.date:
    return EPOCH + dt.timedelta(days=offset)


def build_network(activities, relationships, *, mask=CONTINUOUS, data_date=EPOCH, name="sra"):
    """activities: list of (code, duration_days). relationships: (pred, succ, RelationshipType, lag)."""
    project = M.Project(id=uuid.uuid4(), name=name, data_date=data_date, status="test")
    cal = M.Calendar(
        id=uuid.uuid4(), project=project, name="cal",
        workweek_mask=list(mask), exceptions=[],
    )
    by = {}
    for code, dur in activities:
        by[code] = M.Activity(
            id=uuid.uuid4(), project=project, source_code=code, name=code,
            duration_days=dur, calendar=cal,
        )
    for pred, succ, rtype, lag in relationships:
        M.Relationship(
            id=uuid.uuid4(), project=project, predecessor=by[pred], successor=by[succ],
            type=rtype, lag_days=lag, calendar=cal,
        )
    return project, by
