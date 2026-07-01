"""Builders for clean + defective schedules for the DCMA-14 validator tests.

Continuous calendar (working days == calendar days) keeps the hand-scored expectations simple.
"""
from __future__ import annotations

import datetime as dt
import uuid

from scheduling_platform import models as M

CONTINUOUS = [True] * 7
EPOCH = dt.date(2026, 6, 1)
RT = M.RelationshipType

# The 14 DCMA check names, in spec order.
CHECK_NAMES = [
    "logic",
    "leads",
    "lags",
    "relationship_types",
    "hard_constraints",
    "high_float",
    "negative_float",
    "high_duration",
    "invalid_dates",
    "resources",
    "missed_tasks",
    "cpli",
    "bei",
    "critical_path_test",
]

# Checks whose value is a fraction in [0, 1].
PERCENT_CHECKS = {
    "logic", "leads", "lags", "relationship_types", "hard_constraints", "high_float",
    "negative_float", "high_duration", "resources", "missed_tasks",
}


def build(activities, relationships, *, mask=CONTINUOUS, data_date=EPOCH, name="dcma"):
    project = M.Project(id=uuid.uuid4(), name=name, data_date=data_date, status="test")
    cal = M.Calendar(id=uuid.uuid4(), project=project, name="cal", workweek_mask=list(mask), exceptions=[])
    by = {}
    for a in activities:
        by[a["code"]] = M.Activity(
            id=uuid.uuid4(), project=project, source_code=a["code"], name=a["code"],
            duration_days=a.get("dur", 5), calendar=cal,
            constraint_type=a.get("constraint_type"), constraint_date=a.get("constraint_date"),
            planned_start=a.get("start"), planned_finish=a.get("finish"),
        )
    for (p, s, t, lag) in relationships:
        M.Relationship(
            id=uuid.uuid4(), project=project, predecessor=by[p], successor=by[s],
            type=t, lag_days=lag, calendar=cal,
        )
    return project, by


def clean_chain(n=8, dur=5):
    """A fully-linked FS chain (~40 working days): a schedule that passes all 14 checks."""
    acts = [{"code": f"A{i}", "dur": dur} for i in range(n)]
    rels = [(f"A{i}", f"A{i + 1}", RT.FS, 0) for i in range(n - 1)]
    return build(acts, rels)


def add_activity(project, code, *, dur=5, constraint_type=None, planned_finish=None):
    cal = project.calendars[0]
    a = M.Activity(
        id=uuid.uuid4(), project=project, source_code=code, name=code, duration_days=dur,
        calendar=cal, constraint_type=constraint_type, planned_finish=planned_finish,
    )
    return a


def add_rel(project, by, pred, succ, rtype, lag):
    M.Relationship(
        id=uuid.uuid4(), project=project, predecessor=by[pred], successor=by[succ],
        type=rtype, lag_days=lag, calendar=project.calendars[0],
    )
