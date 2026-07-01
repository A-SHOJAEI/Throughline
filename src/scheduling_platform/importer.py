# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Schedule import / export via MPXJ (the `org.mpxj` namespace, driven through JPype1).

`import_schedule(path)` reads any MPXJ-supported file (XER / MPP / P6 XML / MPX / ...) into the
canonical model; `export_schedule(project, fmt, path)` writes it back out (PMXML). The pair is
lossless on source codes, relationship type + lag (days), calendar working-week, planned dates,
and WBS structure.

Modelling notes
- All MPXJ tasks become canonical Activities (the spec counts every task). A *summary* task (one
  with children) is also represented by a WBSNode; its canonical ``source_code`` is its NAME
  (which survives a PMXML round-trip), whereas a leaf activity keeps its activity-id. This is
  required because PMXML rewrites a summary task's own activity-id into its WBS path.
- Lag and duration are normalised to whole working days.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import uuid
from pathlib import Path

from . import models as M

_RT_BY_VALUE: dict | None = None

# MPXJ hard-constraint types <-> canonical ConstraintType values. AS_SOON_AS_POSSIBLE (the
# default) and START_ON / FINISH_ON have no canonical hard-constraint equivalent -> treated as none.
_MPXJ_TO_CANONICAL_CONSTRAINT = {
    "MUST_START_ON": "MSO",
    "MUST_FINISH_ON": "MFO",
    "START_NO_EARLIER_THAN": "SNET",
    "START_NO_LATER_THAN": "SNLT",
    "FINISH_NO_EARLIER_THAN": "FNET",
    "FINISH_NO_LATER_THAN": "FNLT",
    "AS_LATE_AS_POSSIBLE": "ALAP",
}
_CANONICAL_TO_MPXJ_CONSTRAINT = {v: k for k, v in _MPXJ_TO_CANONICAL_CONSTRAINT.items()}


def _ensure_jvm():
    import jpype
    import mpxj

    if not jpype.isJVMStarted():
        lib = mpxj.mpxj_dir
        jars = [os.path.join(lib, f) for f in os.listdir(lib) if f.endswith(".jar")]
        # "-Xrs" reduces the JVM's use of OS signals, which otherwise collide with pytest's
        # faulthandler (the JVM uses SIGSEGV internally) and crash the test process on Windows.
        jpype.startJVM("-Xrs", classpath=jars)


def _mpxj_relationtype_by_value():
    global _RT_BY_VALUE
    if _RT_BY_VALUE is None:
        import jpype

        RelationType = jpype.JClass("org.mpxj.RelationType")
        _RT_BY_VALUE = {str(v): v for v in RelationType.values()}
    return _RT_BY_VALUE


def _to_datetime(ldt):
    if ldt is None:
        return None
    return dt.datetime(
        ldt.getYear(), ldt.getMonthValue(), ldt.getDayOfMonth(),
        ldt.getHour(), ldt.getMinute(), ldt.getSecond(),
    )


def _to_localdatetime(value):
    import jpype

    LDT = jpype.JClass("java.time.LocalDateTime")
    return LDT.of(value.year, value.month, value.day, value.hour, value.minute, value.second)


def _task_duration(task):
    """The task's duration, preferring getDuration() but falling back to planned duration — XER stores
    the authored duration in the planned-duration field (getDuration() is None on a re-imported XER)."""
    d = task.getDuration()
    return d if d is not None else task.getPlannedDuration()


def _duration_to_days(duration, props):
    if duration is None:
        return 0
    import jpype

    TimeUnit = jpype.JClass("org.mpxj.TimeUnit")
    try:
        converted = duration.convertUnits(TimeUnit.DAYS, props)
        return int(round(converted.getDuration()))
    except Exception:
        return int(round(duration.getDuration()))


def _day_of_week_values():
    import jpype

    return list(jpype.JClass("java.time.DayOfWeek").values())  # MONDAY .. SUNDAY


# --------------------------------------------------------------------------- import


def _is_summary(task):
    children = task.getChildTasks()
    return children is not None and children.size() > 0


def _source_code(task):
    if _is_summary(task):
        name = task.getName()
        return str(name) if name is not None else f"WBS-{task.getUniqueID()}"
    activity_id = task.getActivityID()
    if activity_id is not None and str(activity_id).strip():
        return str(activity_id)
    return f"T-{task.getUniqueID()}"


def _calendar_from_mpxj(cal, project):
    days = _day_of_week_values()
    mask = [bool(cal.isWorkingDay(d)) for d in days]
    exceptions = []
    raw = cal.getCalendarExceptions()
    if raw is not None:
        for ex in raw:
            from_date = ex.getFromDate()
            iso = (
                dt.date(from_date.getYear(), from_date.getMonthValue(), from_date.getDayOfMonth()).isoformat()
                if from_date is not None
                else None
            )
            exceptions.append(
                {"date": iso, "working": bool(ex.getWorking()), "name": str(ex.getName() or "")}
            )
    name = cal.getName()
    return M.Calendar(
        id=uuid.uuid4(),
        project=project,
        name=str(name) if name is not None else f"calendar-{cal.getUniqueID()}",
        workweek_mask=mask,
        exceptions=exceptions,
    )


def import_schedule(path) -> M.Project:
    """Read a schedule file into a canonical (in-memory) Project graph."""
    _ensure_jvm()
    import jpype

    UniversalProjectReader = jpype.JClass("org.mpxj.reader.UniversalProjectReader")
    mpxj_project = UniversalProjectReader().read(str(Path(path)))
    props = mpxj_project.getProjectProperties()

    name = props.getName() if props is not None else None
    project = M.Project(
        id=uuid.uuid4(),
        name=str(name) if name else Path(path).stem,
        data_date=dt.date(2026, 1, 1),  # provisional; replaced below from the project/earliest start
        status="imported",
    )

    # calendars
    cal_by_uid = {}
    for cal in mpxj_project.getCalendars():
        canonical_cal = _calendar_from_mpxj(cal, project)
        cal_by_uid[cal.getUniqueID()] = canonical_cal

    # WBS nodes (from summary tasks) + activities (every task)
    wbs_by_task_uid = {}
    activity_by_task_uid = {}
    earliest = None
    for task in mpxj_project.getTasks():
        # getEffectiveCalendar() resolves to the project default when a task has no calendar of its
        # own (the norm in MS Project), so working-time CPM uses the real working week rather than
        # falling back to a continuous calendar (which mis-dates constraints landing on weekends).
        cal = task.getEffectiveCalendar()
        canonical_cal = cal_by_uid.get(cal.getUniqueID()) if cal is not None else None
        start = _to_datetime(task.getStart())
        finish = _to_datetime(task.getFinish())
        if start is not None and (earliest is None or start < earliest):
            earliest = start
        ctype, cdate = None, None
        mpxj_ct = task.getConstraintType()
        if mpxj_ct is not None:
            canonical = _MPXJ_TO_CANONICAL_CONSTRAINT.get(str(mpxj_ct.name()))
            if canonical is not None:
                ctype = M.ConstraintType(canonical)
                cd = task.getConstraintDate()
                cdate = _to_datetime(cd).date() if cd is not None else None
        activity = M.Activity(
            id=uuid.uuid4(),
            project=project,
            source_code=_source_code(task),
            name=str(task.getName() or ""),
            duration_days=_duration_to_days(_task_duration(task), props),
            planned_start=start,
            planned_finish=finish,
            calendar=canonical_cal,
            constraint_type=ctype,
            constraint_date=cdate,
        )
        activity_by_task_uid[task.getUniqueID()] = (task, activity)

    # build WBS nodes for summary tasks, parented by the nearest summary ancestor
    def nearest_summary_ancestor(task):
        parent = task.getParentTask()
        while parent is not None and not _is_summary(parent):
            parent = parent.getParentTask()
        return parent

    for task, activity in activity_by_task_uid.values():
        if _is_summary(task):
            wbs = task.getWBS()
            node = M.WBSNode(
                id=uuid.uuid4(),
                project=project,
                code=str(wbs) if wbs is not None else str(task.getName() or ""),
                name=str(task.getName() or ""),
            )
            wbs_by_task_uid[task.getUniqueID()] = node

    for task, _activity in activity_by_task_uid.values():
        if _is_summary(task):
            anc = nearest_summary_ancestor(task)
            if anc is not None:
                wbs_by_task_uid[task.getUniqueID()].parent = wbs_by_task_uid.get(anc.getUniqueID())

    # assign each activity's WBS node: a summary -> its own node; a leaf -> its summary parent's node
    for task, activity in activity_by_task_uid.values():
        if _is_summary(task):
            activity.wbs = wbs_by_task_uid.get(task.getUniqueID())
        else:
            anc = nearest_summary_ancestor(task)
            activity.wbs = wbs_by_task_uid.get(anc.getUniqueID()) if anc is not None else None

    # relationships
    rt_names = {str(v): v for v in jpype.JClass("org.mpxj.RelationType").values()}  # noqa: F841
    for task, succ_activity in activity_by_task_uid.values():
        preds = task.getPredecessors()
        if preds is None:
            continue
        for rel in preds:
            pred_task = rel.getPredecessorTask()
            pred_activity = activity_by_task_uid.get(pred_task.getUniqueID())
            if pred_activity is None:
                continue
            M.Relationship(
                id=uuid.uuid4(),
                project=project,
                predecessor=pred_activity[1],
                successor=succ_activity,
                type=M.RelationshipType(str(rel.getType())),
                lag_days=_duration_to_days(rel.getLag(), props),
                calendar=None,
            )

    if earliest is not None:
        project.data_date = earliest.date()
    return project


# --------------------------------------------------------------------------- export


def export_schedule(project: M.Project, fmt: str, path) -> None:
    """Write a canonical Project to a schedule file via MPXJ — P6 XML (pmxml) or Primavera XER (xer)."""
    if fmt not in ("pmxml", "xml", "primavera", "xer"):
        raise ValueError(f"unsupported export format: {fmt!r}")
    _ensure_jvm()
    import jpype

    ProjectFile = jpype.JClass("org.mpxj.ProjectFile")
    TimeUnit = jpype.JClass("org.mpxj.TimeUnit")
    Duration = jpype.JClass("org.mpxj.Duration")
    PrimaveraPMFileWriter = jpype.JClass("org.mpxj.primavera.PrimaveraPMFileWriter")
    LD = jpype.JClass("java.time.LocalDate")
    LT = jpype.JClass("java.time.LocalTime")
    LTR = jpype.JClass("org.mpxj.LocalTimeRange")
    rt_by_value = _mpxj_relationtype_by_value()
    LDT = jpype.JClass("java.time.LocalDateTime")
    constraint_by_name = {str(v.name()): v for v in jpype.JClass("org.mpxj.ConstraintType").values()}
    days = _day_of_week_values()

    pf = ProjectFile()

    # calendars
    cal_objs = {}
    for i, cal in enumerate(project.calendars):
        mpxj_cal = pf.addDefaultBaseCalendar() if i == 0 else pf.addCalendar()
        mpxj_cal.setName(cal.name)
        for idx in range(min(7, len(cal.workweek_mask))):
            day = days[idx]
            working = bool(cal.workweek_mask[idx])
            mpxj_cal.setWorkingDay(day, working)
            if working:  # PMXML requires working hours on every working day
                hours = mpxj_cal.getCalendarHours(day)
                if hours is None:
                    hours = mpxj_cal.addCalendarHours(day)
                hours.add(LTR(LT.of(8, 0), LT.of(16, 0)))
        for ex in cal.exceptions or []:
            if ex.get("date"):
                d = dt.date.fromisoformat(ex["date"])
                exc = mpxj_cal.addCalendarException(LD.of(d.year, d.month, d.day))
                try:
                    exc.setWorking(bool(ex.get("working", False)))
                except Exception:
                    pass
        cal_objs[cal.name] = mpxj_cal

    # WBS summary tasks (by node), in parent-before-child order
    summary_names = {n.name for n in project.wbs_nodes}
    node_tasks = {}

    def node_depth(node):
        d, cur = 0, node
        while cur is not None and cur.parent is not None:
            d += 1
            cur = cur.parent
        return d

    for node in sorted(project.wbs_nodes, key=node_depth):
        parent_task = node_tasks.get(id(node.parent)) if node.parent is not None else None
        t = pf.addTask()
        if parent_task is not None:
            parent_task.addChildTask(t)
        t.setName(node.name)
        node_tasks[id(node)] = t

    def mpxj_task_for(activity):
        return node_tasks.get(id(activity.wbs)) if activity.wbs is not None else None

    # leaf activities (those not represented by a WBS summary)
    task_by_activity = {}
    for activity in project.activities:
        if activity.source_code in summary_names:
            # this activity is a WBS summary; reuse the summary task and stamp planned dates
            summary_task = None
            for node in project.wbs_nodes:
                if node.name == activity.source_code:
                    summary_task = node_tasks.get(id(node))
                    break
            if summary_task is not None:
                task_by_activity[id(activity)] = summary_task
                _stamp_dates_duration(summary_task, activity, Duration, TimeUnit)
            continue
        t = pf.addTask()
        parent = mpxj_task_for(activity)
        if parent is not None:
            parent.addChildTask(t)
        t.setActivityID(activity.source_code)
        t.setName(activity.name or activity.source_code)
        _stamp_dates_duration(t, activity, Duration, TimeUnit)
        if activity.calendar is not None and activity.calendar.name in cal_objs:
            t.setCalendar(cal_objs[activity.calendar.name])
        if activity.constraint_type is not None:
            mpxj_name = _CANONICAL_TO_MPXJ_CONSTRAINT.get(activity.constraint_type.value)
            if mpxj_name in constraint_by_name:
                t.setConstraintType(constraint_by_name[mpxj_name])
                if activity.constraint_date is not None:
                    cd = activity.constraint_date
                    t.setConstraintDate(LDT.of(cd.year, cd.month, cd.day, 0, 0))
        task_by_activity[id(activity)] = t

    # relationships
    Builder = jpype.JClass("org.mpxj.Relation$Builder")
    for rel in project.relationships:
        pred = task_by_activity.get(id(rel.predecessor))
        succ = task_by_activity.get(id(rel.successor))
        if pred is None or succ is None:
            continue
        builder = (
            Builder()
            .predecessorTask(pred)
            .type(rt_by_value[rel.type.value])
            .lag(Duration.getInstance(rel.lag_days, TimeUnit.DAYS))
        )
        succ.addPredecessor(builder)

    if fmt == "xer":
        jpype.JClass("org.mpxj.primavera.PrimaveraXERFileWriter")().write(pf, str(Path(path)))
    else:
        PrimaveraPMFileWriter().write(pf, str(Path(path)))


def _stamp_dates_duration(task, activity, Duration, TimeUnit):
    if activity.planned_start is not None:
        task.setStart(_to_localdatetime(activity.planned_start))
        task.setPlannedStart(_to_localdatetime(activity.planned_start))    # XER target dates round-trip here
    if activity.planned_finish is not None:
        task.setFinish(_to_localdatetime(activity.planned_finish))
        task.setPlannedFinish(_to_localdatetime(activity.planned_finish))
    if activity.duration_days is not None:
        dur = Duration.getInstance(activity.duration_days, TimeUnit.DAYS)
        task.setDuration(dur)
        task.setPlannedDuration(dur)                                       # XER stores duration here


# --------------------------------------------------------------------------- version hash


def network_version_hash(project: M.Project) -> str:
    """Deterministic hash of the network's identity + logic + calendars (round-trip stable)."""
    codes = sorted(a.source_code for a in project.activities)
    rels = sorted(
        (r.predecessor.source_code, r.successor.source_code, r.type.value, r.lag_days)
        for r in project.relationships
    )
    cals = sorted((c.name, tuple(c.workweek_mask)) for c in project.calendars)
    payload = repr((codes, rels, cals)).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
