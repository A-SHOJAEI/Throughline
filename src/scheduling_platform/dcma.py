# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""DCMA-14 + GAO schedule-health validator (Roadmap Phase 1, §7.2).

Objective, fixed-threshold schedule-quality checks that run on every saved schedule: the 14 DCMA
metrics plus a GAO 10-best-practices rollup. Each check reports a value, its (pinned) threshold,
pass/fail, and the offending elements (ADR 0006: compliance is first-class and thresholds do not
drift). Consumes the deterministic CPM kernel for floats / critical path; reads the network and
never mutates a baseline (ADR 0001). A hygiene baseline, not proof of quality.

The canonical in-memory Project does not expose ActualEvent / ResourceAssignment collections, so
the status date, an optional imposed deadline, actual finishes, and the resource-loaded set are
passed in (the persistence layer supplies them). assess() stays a pure function.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from . import cpm
from .models import ConstraintType

HIGH_FLOAT_DAYS = 44
HIGH_DURATION_DAYS = 44

# Canonical thresholds — pinned by a contract test; do not change without an ADR.
THRESHOLDS = {
    "logic": 0.05,
    "leads": 0.0,
    "lags": 0.05,
    "relationship_types": 0.90,
    "hard_constraints": 0.05,
    "high_float": 0.05,
    "negative_float": 0.0,
    "high_duration": 0.05,
    "invalid_dates": 0,
    "resources": 1.0,
    "missed_tasks": 0.05,
    "cpli": 0.95,
    "bei": 0.95,
    "critical_path_test": True,
}

# Constraints that pin a date in a way that can prevent the schedule from moving (DCMA "hard").
_HARD_CONSTRAINTS = {
    ConstraintType.MSO,
    ConstraintType.MFO,
    ConstraintType.SNLT,
    ConstraintType.FNLT,
}


@dataclass(frozen=True)
class CheckResult:
    name: str
    value: float
    threshold: object
    passed: bool
    offenders: list


@dataclass(frozen=True)
class HealthReport:
    checks: dict
    passed: bool
    gao: dict
    provenance: dict


def _as_date(value):
    if value is None:
        return None
    return value.date() if isinstance(value, dt.datetime) else value


def _critical_path_calendar(project, result):
    """The calendar to measure CPL in working days: the one carried by the critical-path activities
    (they share it in the common case). Falls back to the first activity's calendar, then None
    (continuous). CPL is a working-day span, so a single governing calendar is the right unit basis."""
    crit = getattr(result, "critical", set()) or set()
    for a in project.activities:
        if a.id in crit:
            return a.calendar
    return project.activities[0].calendar if project.activities else None


def assess(project, *, status_date=None, deadline=None, actual_finishes=None, resourced=None):
    """Run the 14 DCMA checks + GAO rollup.

    status_date: schedule status date (defaults to project.data_date).
    deadline:    optional imposed project-finish deadline; earlier than the natural finish drives
                 total float negative (checks 7 + 12).
    actual_finishes: {activity_id: date|None} of completed work (checks 9, 11, 13).
    resourced:   set of activity_ids that carry a resource assignment, or None if the schedule is
                 not resource-loaded (check 10 is then N/A and passes).
    """
    status_date = status_date or project.data_date
    actual_finishes = actual_finishes or {}

    # An imposed deadline is honored by the kernel in working time (signed floats), so CPLI and
    # negative-float read real working-day floats rather than a calendar-day offset.
    result = cpm.compute(project, deadline=deadline)
    activities = project.activities
    rels = project.relationships
    n = len(activities)
    m = len(rels)
    tf = result.total_float
    early = result.early

    checks = {}

    def record(name, value, passed, offenders):
        checks[name] = CheckResult(name, value, THRESHOLDS[name], passed, list(offenders))

    # 1. Logic — missing predecessor/successor (one open start and one open end are allowed).
    has_pred = {r.successor.id for r in rels}
    has_succ = {r.predecessor.id for r in rels}
    no_pred = {a.id for a in activities if a.id not in has_pred}
    no_succ = {a.id for a in activities if a.id not in has_succ}
    isolated = no_pred & no_succ
    open_starts = sorted(no_pred - isolated, key=lambda i: early[i][0])
    open_ends = sorted(no_succ - isolated, key=lambda i: early[i][1])
    offenders = isolated | set(open_starts[1:]) | set(open_ends[:-1])  # extra opens beyond one each
    record("logic", (len(offenders) / n) if n else 0.0, len(offenders) / n <= THRESHOLDS["logic"] if n else True, sorted(offenders, key=str))

    # 2. Leads — negative lag (must be zero).
    leads = [r.id for r in rels if (r.lag_days or 0) < 0]
    val = (len(leads) / m) if m else 0.0
    record("leads", val, val <= THRESHOLDS["leads"], leads)

    # 3. Lags — positive lag.
    lags = [r.id for r in rels if (r.lag_days or 0) > 0]
    val = (len(lags) / m) if m else 0.0
    record("lags", val, val <= THRESHOLDS["lags"], lags)

    # 4. Relationship types — >= 90% finish-to-start.
    non_fs = [r.id for r in rels if r.type.value != "FS"]
    val = ((m - len(non_fs)) / m) if m else 1.0
    record("relationship_types", val, val >= THRESHOLDS["relationship_types"], non_fs)

    # 5. Hard constraints.
    hard = [a.id for a in activities if a.constraint_type in _HARD_CONSTRAINTS]
    val = (len(hard) / n) if n else 0.0
    record("hard_constraints", val, val <= THRESHOLDS["hard_constraints"], hard)

    # 6. High float — total float > 44 working days.
    hi_float = [a.id for a in activities if tf[a.id] > HIGH_FLOAT_DAYS]
    val = (len(hi_float) / n) if n else 0.0
    record("high_float", val, val <= THRESHOLDS["high_float"], hi_float)

    # 7. Negative float — the kernel's signed working-day total float (constraints / deadline).
    neg = [a.id for a in activities if tf[a.id] < 0]
    val = (len(neg) / n) if n else 0.0
    record("negative_float", val, val <= THRESHOLDS["negative_float"], neg)

    # 8. High duration — duration > 44 working days.
    hi_dur = [a.id for a in activities if (a.duration_days or 0) > HIGH_DURATION_DAYS]
    val = (len(hi_dur) / n) if n else 0.0
    record("high_duration", val, val <= THRESHOLDS["high_duration"], hi_dur)

    # 9. Invalid dates — forecast finish in the past (incomplete) or an actual finish in the future.
    invalid = []
    for a in activities:
        pf = _as_date(a.planned_finish)
        completed = actual_finishes.get(a.id) is not None
        if pf is not None and pf < status_date and not completed:
            invalid.append(a.id)
    invalid += [aid for aid, fin in actual_finishes.items() if fin is not None and fin > status_date]
    record("invalid_dates", len(invalid), len(invalid) <= THRESHOLDS["invalid_dates"], invalid)

    # 10. Resources — 100% assigned when the schedule is resource-loaded (N/A otherwise).
    if resourced is None:
        record("resources", 1.0, True, [])
    else:
        unassigned = [a.id for a in activities if a.id not in resourced]
        val = ((n - len(unassigned)) / n) if n else 1.0
        record("resources", val, val >= THRESHOLDS["resources"], unassigned)

    # 11. Missed tasks — scheduled to finish by the status date but not actually complete.
    missed = []
    for a in activities:
        pf = _as_date(a.planned_finish)
        fin = actual_finishes.get(a.id)
        if pf is not None and pf <= status_date and not (fin is not None and fin <= status_date):
            missed.append(a.id)
    val = (len(missed) / n) if n else 0.0
    record("missed_tasks", val, val <= THRESHOLDS["missed_tasks"], missed)

    # 12. CPLI = (critical path length + critical-path total float) / critical path length, ALL in
    # WORKING days (A5). CP total float is already the minimum (most negative) working-day float; CPL is
    # the project span measured in working days under the critical-path calendar, so the ratio is
    # unit-consistent on real non-7-day calendars (on a continuous calendar it equals the calendar-day span).
    earliest_start = min((early[a.id][0] for a in activities), default=result.project_finish)
    cp_cal = _critical_path_calendar(project, result)
    cpl = cpm.working_days_between(cp_cal, earliest_start, result.project_finish)
    cp_float = min(tf.values(), default=0)
    cpli = ((cpl + cp_float) / cpl) if cpl > 0 else 1.0
    record("cpli", cpli, cpli >= THRESHOLDS["cpli"], [])

    # 13. BEI = tasks actually completed / tasks scheduled to complete by the status date.
    scheduled = [a for a in activities if (pf := _as_date(a.planned_finish)) is not None and pf <= status_date]
    completed = [aid for aid, fin in actual_finishes.items() if fin is not None and fin <= status_date]
    bei = (len(completed) / len(scheduled)) if scheduled else 1.0
    record("bei", bei, bei >= THRESHOLDS["bei"], [])

    # 14. Critical-path test — a continuous critical path from an open start to an open end exists.
    cp_ok = bool(result.critical_paths) and (m > 0 or n <= 1) and any(
        p and p[0] in no_pred and p[-1] in no_succ for p in result.critical_paths
    )
    record("critical_path_test", cp_ok, cp_ok is THRESHOLDS["critical_path_test"], [])

    overall = all(c.passed for c in checks.values())
    gao = {
        "comprehensive": checks["logic"].passed and checks["resources"].passed,
        "well_constructed": all(
            checks[k].passed for k in ("leads", "lags", "relationship_types", "hard_constraints")
        ),
        "credible": all(
            checks[k].passed for k in ("critical_path_test", "cpli", "high_float", "negative_float")
        ),
        "controlled": all(checks[k].passed for k in ("bei", "missed_tasks", "invalid_dates")),
    }
    provenance = {
        "engine": "scheduling_platform.dcma",
        "version": "1",
        "standard": "DCMA-14 + GAO",
        "status_date": status_date.isoformat(),
        "activity_count": n,
        "relationship_count": m,
    }
    return HealthReport(checks, overall, gao, provenance)
