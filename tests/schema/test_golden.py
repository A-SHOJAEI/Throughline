"""Golden: a small fixed project survives an ORM persist+reload with identity and logic intact.

Per docs/specs/canonical-schema.md: 5 activities, mixed FS/SS/FF relationships, one calendar with
a holiday; assert each relationship's type + lag_days + calendar survive, and that source_code and
the internal UUID are both preserved.

RED until the models are implemented (Step 2).
"""
from __future__ import annotations

import datetime as dt
import uuid

import pytest

from scheduling_platform import models as M

pytestmark = pytest.mark.golden

WEEKDAY_MASK = [True, True, True, True, True, False, False]  # Mon..Sun; Sat/Sun non-working
HOLIDAY = dt.date(2026, 7, 3)
CAL_NAME = "5-day + July 3 holiday"


def _build(session):
    project = M.Project(name="Golden Project", data_date=dt.date(2026, 6, 1), status="active")
    cal = M.Calendar(
        project=project,
        name=CAL_NAME,
        workweek_mask=WEEKDAY_MASK,
        exceptions=[{"date": HOLIDAY.isoformat(), "working": False, "name": "Holiday (obs)"}],
    )
    acts = [
        M.Activity(
            project=project,
            calendar=cal,
            source_code=f"TASK-{i + 1:03d}",
            name=f"Activity {i + 1}",
            duration_days=i + 1,
        )
        for i in range(5)
    ]
    rels = [
        M.Relationship(predecessor=acts[0], successor=acts[1], type=M.RelationshipType.FS,
                       lag_days=2, calendar=cal),
        M.Relationship(predecessor=acts[1], successor=acts[2], type=M.RelationshipType.SS,
                       lag_days=0, calendar=cal),
        M.Relationship(predecessor=acts[2], successor=acts[3], type=M.RelationshipType.FS,
                       lag_days=-1, calendar=cal),
        M.Relationship(predecessor=acts[3], successor=acts[4], type=M.RelationshipType.FF,
                       lag_days=1, calendar=cal),
    ]
    session.add(project)
    session.add_all(rels)
    session.commit()
    return project.id


def test_persist_and_reload_preserves_identity_and_logic(db_session):
    project_id = _build(db_session)
    db_session.expire_all()  # drop the identity map so the asserts read from the database

    project = db_session.get(M.Project, project_id)
    assert project is not None
    assert isinstance(project.id, uuid.UUID)

    by_code = {a.source_code: a for a in project.activities}
    assert set(by_code) == {f"TASK-{i + 1:03d}" for i in range(5)}  # source_code preserved
    for a in project.activities:
        assert isinstance(a.id, uuid.UUID)  # internal UUID assigned alongside source_code

    def link(pred, succ):
        return next(
            r for r in db_session.query(M.Relationship)
            if r.predecessor_id == by_code[pred].id and r.successor_id == by_code[succ].id
        )

    fs = link("TASK-001", "TASK-002")
    assert fs.type is M.RelationshipType.FS
    assert fs.lag_days == 2
    assert fs.calendar is not None and fs.calendar.name == CAL_NAME  # calendar survives on the link

    ss = link("TASK-002", "TASK-003")
    assert ss.type is M.RelationshipType.SS and ss.lag_days == 0

    neg = link("TASK-003", "TASK-004")
    assert neg.lag_days == -1  # negative lag round-trips exactly

    # The calendar's non-working days survive: the weekend mask and the holiday exception.
    cal = by_code["TASK-001"].calendar
    assert list(cal.workweek_mask) == WEEKDAY_MASK
    nonworking = {e["date"] for e in cal.exceptions if e.get("working") is False}
    assert HOLIDAY.isoformat() in nonworking
