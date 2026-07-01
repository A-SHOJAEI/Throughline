"""Build small in-memory canonical Project graphs for property + edge tests.

Imports the (already-implemented) models; does NOT need the importer. Assigns UUIDs explicitly so
the in-memory graph has stable ids without a DB flush.
"""
from __future__ import annotations

import datetime as dt
import uuid

from scheduling_platform import models as M


def build_project(name, activities, relationships, calendars=None):
    """activities: list of {code, name?, dur?, start?, finish?, cal_idx?}.
    relationships: list of (pred_idx, succ_idx, RelationshipType, lag_days).
    calendars: list of (name, workweek_mask); defaults to one 5-day calendar.
    """
    project = M.Project(id=uuid.uuid4(), name=name, data_date=dt.date(2026, 1, 1), status="test")
    cal_specs = calendars or [("Standard", [True] * 5 + [False] * 2)]
    cals = [
        M.Calendar(id=uuid.uuid4(), project=project, name=cn, workweek_mask=list(mask), exceptions=[])
        for cn, mask in cal_specs
    ]
    acts = []
    for spec in activities:
        acts.append(
            M.Activity(
                id=uuid.uuid4(),
                project=project,
                source_code=spec["code"],
                name=spec.get("name", spec["code"]),
                duration_days=spec.get("dur", 1),
                planned_start=spec.get("start"),
                planned_finish=spec.get("finish"),
                calendar=cals[spec.get("cal_idx", 0)],
                constraint_type=spec.get("constraint_type"),
                constraint_date=spec.get("constraint_date"),
            )
        )
    for pred_idx, succ_idx, rtype, lag in relationships:
        M.Relationship(
            id=uuid.uuid4(),
            project=project,
            predecessor=acts[pred_idx],
            successor=acts[succ_idx],
            type=rtype,
            lag_days=lag,
            calendar=cals[0],
        )
    return project
