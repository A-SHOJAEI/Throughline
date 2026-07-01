"""Golden: hand-scored reference schedules.

A clean fully-linked FS chain passes all 14 checks; a deliberately-bad schedule (missing logic,
leads, lag abuse, non-FS relationships, hard constraints, high duration) trips the corresponding
fail conditions. RED until scheduling_platform.dcma is implemented.
"""
from __future__ import annotations

import datetime as dt

from _dcma import CHECK_NAMES, EPOCH, add_activity, add_rel, clean_chain
from scheduling_platform import dcma
from scheduling_platform import models as M
from scheduling_platform.models import RelationshipType as RT


def test_clean_schedule_passes_all_14():
    proj, _ = clean_chain()
    report = dcma.assess(proj)

    for name in CHECK_NAMES:
        assert report.checks[name].passed, f"{name} should pass on a clean schedule (value={report.checks[name].value})"
    assert report.passed

    # Hand-scored values on the clean chain:
    assert report.checks["relationship_types"].value == 1.0  # 100% FS
    assert report.checks["leads"].value == 0.0
    assert report.checks["lags"].value == 0.0
    assert report.checks["hard_constraints"].value == 0.0
    assert report.checks["cpli"].value == 1.0                # no deadline pressure -> CPLI == 1
    assert report.checks["critical_path_test"].passed


def test_deliberately_bad_schedule_trips_fail_conditions():
    proj, by = clean_chain(n=8, dur=5)

    add_activity(proj, "DANGLE")                       # 1. missing logic (no pred / no succ)
    add_rel(proj, by, "A0", "A3", RT.FS, -2)           # 2. lead (negative lag)
    add_rel(proj, by, "A1", "A4", RT.FS, 3)            # 3. lag (positive lag)
    add_rel(proj, by, "A2", "A5", RT.SS, 0)            # 4. non-FS relationship
    add_rel(proj, by, "A0", "A6", RT.FF, 0)            # 4. non-FS relationship
    by["A1"].constraint_type = M.ConstraintType.MFO    # 5. hard constraint
    by["A1"].constraint_date = dt.date(2026, 7, 1)
    by["A6"].duration_days = 60                        # 8. high duration (> 44)

    report = dcma.assess(proj)

    assert not report.checks["logic"].passed
    assert not report.checks["leads"].passed
    assert not report.checks["lags"].passed
    assert not report.checks["relationship_types"].passed
    assert not report.checks["hard_constraints"].passed
    assert not report.checks["high_duration"].passed
    assert not report.passed

    # Offenders are reported (provenance: which activities tripped the rule).
    assert by["A6"].id in report.checks["high_duration"].offenders
    assert by["A1"].id in report.checks["hard_constraints"].offenders


def test_imposed_deadline_creates_negative_float_and_low_cpli():
    # A deadline earlier than the natural finish drives total float negative on the critical path.
    proj, _ = clean_chain(n=8, dur=5)  # ~40 working days
    deadline = EPOCH + dt.timedelta(days=30)

    report = dcma.assess(proj, deadline=deadline)

    assert not report.checks["negative_float"].passed   # critical path can't meet the deadline
    assert report.checks["negative_float"].value > 0.0
    assert not report.checks["cpli"].passed             # CPLI = (CPL + CP_float)/CPL < 0.95
    assert report.checks["cpli"].value < 0.95
