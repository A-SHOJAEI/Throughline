"""Helpers for the progress-ingestion tests: a small canonical project + a ProgressStore + an
observation-payload builder. Offline (in-memory), mirroring the ProgressObservation/ActualEvent
canonical entities (models/observation.py)."""
from __future__ import annotations

import datetime as dt
import uuid

from scheduling_platform import models as M
from scheduling_platform import progress

EPOCH = dt.date(2026, 6, 1)


def project():
    p = M.Project(id=uuid.uuid4(), name="P", data_date=EPOCH, status="active")
    cal = M.Calendar(id=uuid.uuid4(), project=p, name="cal", workweek_mask=[True] * 7, exceptions=[])
    for code, dur in [("A", 10), ("B", 5), ("C", 8)]:
        M.Activity(id=uuid.uuid4(), project=p, source_code=code, name=code, duration_days=dur, calendar=cal)
    return p


PROJECT_ID = uuid.uuid4()


def store():
    return progress.ProgressStore()


def obs_data(**override):
    base = dict(
        project_id=PROJECT_ID,
        status_ts=dt.datetime(2026, 6, 15, 9, 0),
        source_system="manual",
        confidence=0.95,
        provenance_uri="manual://pm/2026-06-15",
        candidate_activity=["A"],
        est_pct=0.5,
    )
    base.update(override)
    return base
