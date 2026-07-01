# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Deterministic, calendar-aware CPM kernel (Roadmap Phase 1, §7.1).

Instant working-time model (the spec's formulas): EF = ES + duration working days; forward
ES_j = max over preds of {FS: EF_i+lag, SS: ES_i+lag, FF: EF_i+lag-d_j, SF: ES_i+lag-d_j};
backward symmetric; TF = LS - ES; critical <=> TF == 0. Dates are reported to the working day with
EF/LF = the activity's LAST working day (inclusive). Topological order + cycle detection use an
explicit Kahn's-algorithm pass (ADR 0002: traversal lives in code, not a graph DB).

Per ADR 0002, the canonical network is loaded ONCE into plain integer-indexed arrays (no UUID
hashing or SQLAlchemy attribute access in the hot loops), then the arithmetic is this explicit
kernel. The kernel reads the network in memory and never mutates a BaselineVersion (ADR 0001).

Hard date constraints (Activity.constraint_type + constraint_date) are enforced in working time on
the activity's own calendar (docs/specs/cpm-constraints.md). Precedence: Mandatory Start/Finish
(MSO/MFO) OVERRIDE predecessor logic and the data-date floor (they pin ES/EF, may pull an activity
before its predecessors and so push negative float onto them); Start/Finish-No-Earlier-Than
(SNET/FNET) floor the early dates relative to logic; Start/Finish-No-Later-Than (SNLT/FNLT) cap the
late dates (backward only) and can drive negative float. Total float is therefore SIGNED (a binding
constraint can make TF < 0); free float stays clamped >= 0; an activity is critical when TF <= 0.
ALAP is not yet enforced (deferred; documented).
"""
from __future__ import annotations

import datetime as dt
from collections import deque
from dataclasses import dataclass

from .errors import ScheduleCycleError

_DAY = dt.timedelta(days=1)
_CONTINUOUS_MASK = (True,) * 7


# --------------------------------------------------------------------------- calendar operator


def _cal_spec(calendar):
    """(workweek_mask tuple, {iso_date: working}) for a canonical Calendar (or a continuous default)."""
    if calendar is None or not calendar.workweek_mask:
        return _CONTINUOUS_MASK, {}
    mask = tuple(bool(x) for x in calendar.workweek_mask)
    exc = {e["date"]: bool(e.get("working", False)) for e in (calendar.exceptions or []) if e.get("date")}
    return mask, exc


def _is_working(mask, exc, d):
    if exc:  # only pay for isoformat() when the calendar actually has exceptions
        iso = d.isoformat()
        if iso in exc:
            return exc[iso]
    return mask[d.weekday()]


def _next_working(mask, exc, d):
    if not exc and mask == _CONTINUOUS_MASK:  # fast path: every day works
        return d
    cur = d
    for _ in range(3660):  # ~10 years; guards an all-non-working calendar
        if _is_working(mask, exc, cur):
            return cur
        cur += _DAY
    raise ValueError("calendar has no working day in range")


def _prev_working(mask, exc, d):
    """The working day on or before d (for finish-date constraints on a non-working day)."""
    if not exc and mask == _CONTINUOUS_MASK:  # fast path
        return d
    cur = d
    for _ in range(3660):
        if _is_working(mask, exc, cur):
            return cur
        cur -= _DAY
    raise ValueError("calendar has no working day in range")


def _add_working_days(mask, exc, d, n):
    """From working day `d`, move `n` working days (n may be negative). n == 0 -> d."""
    if n == 0:
        return d
    if not exc and mask == _CONTINUOUS_MASK:  # fast path: plain date arithmetic
        return d + dt.timedelta(days=n)
    step = _DAY if n > 0 else -_DAY
    remaining = abs(n)
    cur = d
    for _ in range(3660 * abs(n) + 3660):   # guard an all-non-working calendar (mirrors _next/_prev_working)
        if remaining == 0:
            return cur
        cur += step
        if _is_working(mask, exc, cur):
            remaining -= 1
    raise ValueError("calendar has no working day in range")


def _working_days_between(mask, exc, a, b):
    """Working-day steps from a to b (returns 0 if b <= a)."""
    if b <= a:
        return 0
    if not exc and mask == _CONTINUOUS_MASK:  # fast path
        return (b - a).days
    n = 0
    cur = a
    while cur < b:
        cur += _DAY
        if _is_working(mask, exc, cur):
            n += 1
    return n


def _signed_working_days_between(mask, exc, a, b):
    """Signed working-day distance: +wd(a,b) if b >= a, else -wd(b,a).

    Total float uses this so a binding date constraint can legitimately yield TF < 0.
    """
    if b >= a:
        return _working_days_between(mask, exc, a, b)
    return -_working_days_between(mask, exc, b, a)


def working_days_between(calendar, a, b) -> int:
    """Public: working-day steps from `a` to `b` under `calendar` (0 if `b <= a`). `calendar=None` ⇒
    the continuous default, so this reduces to `(b - a).days`. The single source of truth for any metric
    that must measure span in working time rather than calendar days (CPLI, the PV/EVM curve)."""
    mask, exc = _cal_spec(calendar)
    return _working_days_between(mask, exc, a, b)


def signed_working_days_between(calendar, a, b) -> int:
    """Public: signed working-day distance under `calendar` (negative when `b < a`)."""
    mask, exc = _cal_spec(calendar)
    return _signed_working_days_between(mask, exc, a, b)


def add_working_days(calendar, d, n):
    """Public: move `n` working days from `d` under `calendar` (n may be negative; n == 0 ⇒ d)."""
    mask, exc = _cal_spec(calendar)
    return _add_working_days(mask, exc, d, n)


def _fin_pin(mask, exc, c, d):
    """Forward ES that lands the reported finish on working-day c (a d==0 milestone pins to c)."""
    last = _prev_working(mask, exc, c)
    return last if d == 0 else _add_working_days(mask, exc, last, 1 - d)


def _fin_inst(mask, exc, c, d):
    """Backward LF instant that pins the reported late finish to working-day c."""
    last = _prev_working(mask, exc, c)
    return last if d == 0 else _add_working_days(mask, exc, last, 1)


# --------------------------------------------------------------------------- core solve


@dataclass
class _Solved:
    ids: list          # index -> activity.id
    dur: list          # index -> duration (working days)
    cal: list          # index -> (mask, exc)
    succs: list        # index -> [(pred_idx, succ_idx, type, lag, rel_spec_or_None), ...]
    es: list           # index -> ES date
    ef: list           # index -> EF instant date (day after the last working day)
    lf: list           # index -> LF instant date
    tf: list           # index -> total float (working days)
    ff: list           # index -> free float (working days)
    project_finish: dt.date

    @property
    def n(self):
        return len(self.ids)


_ENFORCED_CONSTRAINTS = {"SNET", "FNET", "SNLT", "FNLT", "MSO", "MFO"}  # ALAP deferred


def _constraint(activity):
    """(constraint_type value, date) when both are set and the type is enforced, else None."""
    ct = activity.constraint_type
    cd = activity.constraint_date
    if ct is None or cd is None:
        return None
    name = ct.value
    return (name, cd) if name in _ENFORCED_CONSTRAINTS else None


def _solve(project, deadline=None) -> _Solved:
    activities = project.activities
    n = len(activities)
    spec_cache = {}

    def spec(calendar):
        key = id(calendar)
        s = spec_cache.get(key)
        if s is None:
            s = _cal_spec(calendar)
            spec_cache[key] = s
        return s

    # Materialize the network ONCE into plain integer-indexed arrays (ADR 0002).
    index = {}
    ids, dur, cal, con = [], [], [], []
    for i, a in enumerate(activities):
        index[a.id] = i
        ids.append(a.id)
        dur.append(a.duration_days or 0)
        cal.append(spec(a.calendar))
        con.append(_constraint(a))
    preds = [[] for _ in range(n)]
    succs = [[] for _ in range(n)]
    for r in project.relationships:
        pi = index[r.predecessor.id]
        si = index[r.successor.id]
        rspec = spec(r.calendar) if r.calendar is not None else None
        rec = (pi, si, r.type.value, r.lag_days or 0, rspec)
        preds[si].append(rec)
        succs[pi].append(rec)

    # Topological order (Kahn) on indices.
    indeg = [len(preds[i]) for i in range(n)]
    queue = deque(i for i in range(n) if indeg[i] == 0)
    order = []
    while queue:
        u = queue.popleft()
        order.append(u)
        for (_pi, si, *_rest) in succs[u]:
            indeg[si] -= 1
            if indeg[si] == 0:
                queue.append(si)
    if len(order) != n:
        raise ScheduleCycleError("activity network contains a cycle")

    data_date = project.data_date
    es = [None] * n
    ef = [None] * n
    for i in order:
        mask, exc = cal[i]
        d = dur[i]
        best = _next_working(mask, exc, data_date)
        for (pi, _si, t, lag, rspec) in preds[i]:
            rmask, rexc = rspec if rspec is not None else (mask, exc)
            if t == "FS":
                cand = _next_working(mask, exc, _add_working_days(rmask, rexc, ef[pi], lag))
            elif t == "SS":
                cand = _next_working(mask, exc, _add_working_days(rmask, rexc, es[pi], lag))
            elif t == "FF":
                cand = _add_working_days(mask, exc, _add_working_days(rmask, rexc, ef[pi], lag), -d)
            elif t == "SF":
                cand = _add_working_days(mask, exc, _add_working_days(rmask, rexc, es[pi], lag), -d)
            else:
                cand = best
            if cand > best:
                best = cand
        c = con[i]
        if c is not None:  # forward effect of a date constraint (working time, activity calendar)
            ctype, cdate = c
            if ctype == "MSO":        # Mandatory Start: pin ES, overriding logic + data-date floor
                best = _next_working(mask, exc, cdate)
            elif ctype == "MFO":      # Mandatory Finish: pin so the reported EF lands on cdate
                best = _fin_pin(mask, exc, cdate, d)
            elif ctype == "SNET":     # Start No Earlier Than: floor ES
                floor = _next_working(mask, exc, cdate)
                if floor > best:
                    best = floor
            elif ctype == "FNET":     # Finish No Earlier Than: floor the finish, reflow ES
                floor = _fin_pin(mask, exc, cdate, d)
                if floor > best:
                    best = floor
            # SNLT / FNLT: no forward effect
        es[i] = best
        ef[i] = _add_working_days(mask, exc, best, d)

    project_finish = max(ef) if ef else data_date
    deadline_instant = deadline if deadline is not None else project_finish

    lf = [None] * n
    for i in reversed(order):
        mask, exc = cal[i]
        d = dur[i]
        best = deadline_instant
        for (_pi, si, t, lag, rspec) in succs[i]:
            kmask, kexc = cal[si]
            ls_k = _add_working_days(kmask, kexc, lf[si], -dur[si])
            rmask, rexc = rspec if rspec is not None else (mask, exc)
            if t == "FS":
                cand = _add_working_days(rmask, rexc, ls_k, -lag)
            elif t == "SS":
                cand = _add_working_days(mask, exc, _add_working_days(rmask, rexc, ls_k, -lag), d)
            elif t == "FF":
                cand = _add_working_days(rmask, rexc, lf[si], -lag)
            elif t == "SF":
                cand = _add_working_days(mask, exc, _add_working_days(rmask, rexc, lf[si], -lag), d)
            else:
                cand = _add_working_days(rmask, rexc, ls_k, -lag)
            if cand < best:
                best = cand
        c = con[i]
        if c is not None:  # backward effect of a date constraint
            ctype, cdate = c
            if ctype == "MSO":        # pin late start == cdate  (LF_inst = cdate + dur)
                best = _add_working_days(mask, exc, _next_working(mask, exc, cdate), d)
            elif ctype == "MFO":      # pin reported late finish == cdate
                best = _fin_inst(mask, exc, cdate, d)
            elif ctype == "SNLT":     # Start No Later Than: cap the late start
                cap = _add_working_days(mask, exc, _next_working(mask, exc, cdate), d)
                if cap < best:
                    best = cap
            elif ctype == "FNLT":     # Finish No Later Than: cap the late finish
                cap = _fin_inst(mask, exc, cdate, d)
                if cap < best:
                    best = cap
            # SNET / FNET: no backward effect
        lf[i] = best

    tf = [0] * n
    ff = [0] * n
    for i in order:
        mask, exc = cal[i]
        d = dur[i]
        ls = _add_working_days(mask, exc, lf[i], -d)
        tf[i] = _signed_working_days_between(mask, exc, es[i], ls)  # signed: binding constraint -> TF < 0
        gaps = []
        for (_pi, si, t, lag, rspec) in succs[i]:
            if t == "FS":
                rmask, rexc = rspec if rspec is not None else (mask, exc)
                basis = _add_working_days(rmask, rexc, ef[i], lag)
                gaps.append(_working_days_between(mask, exc, basis, es[si]))
        ffv = min(gaps) if gaps else _working_days_between(mask, exc, ef[i], deadline_instant)
        ff[i] = ffv if ffv > 0 else 0

    return _Solved(ids, dur, cal, succs, es, ef, lf, tf, ff, project_finish)


def _report_es_ef(s, i):
    mask, exc = s.cal[i]
    d = s.dur[i]
    return s.es[i], (_add_working_days(mask, exc, s.es[i], d - 1) if d >= 1 else s.es[i])


def _report_ls_lf(s, i):
    mask, exc = s.cal[i]
    d = s.dur[i]
    lf = s.lf[i]
    return _add_working_days(mask, exc, lf, -d), (_add_working_days(mask, exc, lf, -1) if d >= 1 else lf)


def _paths(critical, succs, ids):
    csucc = {i: [] for i in critical}
    indeg = {i: 0 for i in critical}
    for i in critical:
        for (_pi, si, *_rest) in succs[i]:
            if si in critical:
                csucc[i].append(si)
                indeg[si] += 1
    paths = []
    for src in sorted(i for i in critical if indeg[i] == 0):
        stack = [[src]]
        while stack:
            path = stack.pop()
            nexts = csucc[path[-1]]
            if not nexts:
                paths.append(path)
            elif len(nexts) == 1:  # extend chains in place (avoids O(V^2) copying)
                path.append(nexts[0])
                stack.append(path)
            else:
                for nxt in sorted(nexts):
                    stack.append(path + [nxt])
    return [[ids[i] for i in p] for p in paths]


# --------------------------------------------------------------------------- public API


def forward_pass(project):
    s = _solve(project)
    return {s.ids[i]: _report_es_ef(s, i) for i in range(s.n)}


def backward_pass(project, deadline=None):
    s = _solve(project, deadline=deadline)
    return {s.ids[i]: _report_ls_lf(s, i) for i in range(s.n)}


def floats(project):
    s = _solve(project)
    return {s.ids[i]: (s.tf[i], s.ff[i]) for i in range(s.n)}


def critical_paths(project):
    s = _solve(project)
    return _paths({i for i in range(s.n) if s.tf[i] <= 0}, s.succs, s.ids)


def near_critical(project, threshold_days):
    s = _solve(project)
    return [s.ids[i] for i in range(s.n) if 0 < s.tf[i] <= threshold_days]


@dataclass(frozen=True)
class CpmResult:
    early: dict
    late: dict
    total_float: dict
    free_float: dict
    critical: frozenset
    critical_paths: list
    project_finish: dt.date
    provenance: dict


def compute(project, deadline=None) -> CpmResult:
    s = _solve(project, deadline=deadline)
    early = {s.ids[i]: _report_es_ef(s, i) for i in range(s.n)}
    late = {s.ids[i]: _report_ls_lf(s, i) for i in range(s.n)}
    total_float = {s.ids[i]: s.tf[i] for i in range(s.n)}
    free_float = {s.ids[i]: s.ff[i] for i in range(s.n)}
    critical = frozenset(s.ids[i] for i in range(s.n) if s.tf[i] <= 0)
    cpaths = _paths({i for i in range(s.n) if s.tf[i] <= 0}, s.succs, s.ids)
    provenance = {
        "engine": "scheduling_platform.cpm",
        "version": "1",
        "method": "forward-backward working-time pass",
        "activity_count": len(project.activities),
        "relationship_count": len(project.relationships),
    }
    return CpmResult(early, late, total_float, free_float, critical, cpaths, s.project_finish, provenance)


@dataclass(frozen=True)
class ScheduleDiff:
    """The change set from a baseline schedule to a current one (ADR 0001: read-only on both)."""
    added_activities: list
    removed_activities: list
    duration_changes: list      # [{code, baseline, current}]
    constraint_changes: list    # [{code, baseline, current}]  (each = (type, date) | None)
    date_shifts: list           # [{code, es_shift_wd, ef_shift_wd}]  (signed working days)
    logic_added: list           # [{predecessor, successor, type, lag}]
    logic_removed: list
    logic_retyped: list         # [{predecessor, successor, from, to}]
    lag_changes: list           # [{predecessor, successor, from, to}]
    provenance: dict

    @property
    def is_empty(self) -> bool:
        return not (self.added_activities or self.removed_activities or self.duration_changes
                    or self.constraint_changes or self.date_shifts or self.logic_added
                    or self.logic_removed or self.logic_retyped or self.lag_changes)


def diff(baseline, current) -> ScheduleDiff:
    """Baseline-vs-current schedule diff. Matches activities + relationships by source_code (by value,
    never by object identity), reports date shifts in working days via each activity's calendar, and
    NEVER mutates either schedule."""
    b_acts = {a.source_code: a for a in baseline.activities}
    c_acts = {a.source_code: a for a in current.activities}
    common = sorted(set(b_acts) & set(c_acts))

    added = sorted(set(c_acts) - set(b_acts))
    removed = sorted(set(b_acts) - set(c_acts))
    duration_changes = [{"code": c, "baseline": b_acts[c].duration_days, "current": c_acts[c].duration_days}
                        for c in common if b_acts[c].duration_days != c_acts[c].duration_days]
    constraint_changes = [{"code": c, "baseline": _constraint(b_acts[c]), "current": _constraint(c_acts[c])}
                          for c in common if _constraint(b_acts[c]) != _constraint(c_acts[c])]

    br, cr = compute(baseline), compute(current)
    b_early = {a.source_code: br.early[a.id] for a in baseline.activities}
    c_early = {a.source_code: cr.early[a.id] for a in current.activities}
    date_shifts = []
    for c in common:
        mask, exc = _cal_spec(c_acts[c].calendar)
        b_es, b_ef = b_early[c]
        c_es, c_ef = c_early[c]
        es_shift = _signed_working_days_between(mask, exc, b_es, c_es)
        ef_shift = _signed_working_days_between(mask, exc, b_ef, c_ef)
        if es_shift or ef_shift:
            date_shifts.append({"code": c, "es_shift_wd": es_shift, "ef_shift_wd": ef_shift})

    def _rels(project):
        return {(r.predecessor.source_code, r.successor.source_code): r for r in project.relationships}

    b_rels, c_rels = _rels(baseline), _rels(current)
    logic_added = [{"predecessor": k[0], "successor": k[1], "type": c_rels[k].type.value,
                    "lag": c_rels[k].lag_days or 0} for k in sorted(set(c_rels) - set(b_rels))]
    logic_removed = [{"predecessor": k[0], "successor": k[1], "type": b_rels[k].type.value,
                      "lag": b_rels[k].lag_days or 0} for k in sorted(set(b_rels) - set(c_rels))]
    logic_retyped, lag_changes = [], []
    for k in sorted(set(b_rels) & set(c_rels)):
        bt, ct = b_rels[k].type.value, c_rels[k].type.value
        if bt != ct:
            logic_retyped.append({"predecessor": k[0], "successor": k[1], "from": bt, "to": ct})
        bl, cl = b_rels[k].lag_days or 0, c_rels[k].lag_days or 0
        if bl != cl:
            lag_changes.append({"predecessor": k[0], "successor": k[1], "from": bl, "to": cl})

    return ScheduleDiff(
        added_activities=added, removed_activities=removed, duration_changes=duration_changes,
        constraint_changes=constraint_changes, date_shifts=date_shifts, logic_added=logic_added,
        logic_removed=logic_removed, logic_retyped=logic_retyped, lag_changes=lag_changes,
        provenance={"engine": "scheduling_platform.cpm", "method": "baseline-vs-current diff "
                    "(working-day date shifts; by-value matching)"},
    )
