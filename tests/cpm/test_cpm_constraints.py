"""Hard-constraint enforcement in the CPM pass (docs/specs/cpm-constraints.md, Phase 1.5).

Hand-worked oracles on the CONTINUOUS calendar (working day == calendar day) unless a case is
explicitly about calendar composition. Constraint dates are set on the in-memory activities after
`build_network` (the builder itself stays constraint-agnostic).

Convention (matches test_cpm_golden.py): forward_pass -> {id: (ES, EF)} reported to the working day
(EF = last working day, inclusive); backward_pass -> {id: (LS, LF)}; floats -> {id: (TF, FF)} where
TF is SIGNED working days (a binding date constraint may legitimately drive TF < 0).

RED until cpm.py enforces constraints (today it ignores constraint_type/date, and TF is clamped >= 0).
"""
from __future__ import annotations

import datetime as dt

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from _cpm import FIVE_DAY, build_network, day, id_to_code
from scheduling_platform import cpm
from scheduling_platform import models as M
from scheduling_platform.models import ConstraintType as CT
from scheduling_platform.models import RelationshipType as RT


def _set(activity, ctype, cdate):
    activity.constraint_type = ctype
    activity.constraint_date = cdate


# ----------------------------------------------------------------------------- golden (one per type)


@pytest.mark.golden
def test_snet_delays_the_downstream_chain():
    # A->B->C (FS0, dur 2 each). SNET on A pushes the whole chain forward by 4 days.
    proj, a = build_network(
        [("A", 2), ("B", 2), ("C", 2)],
        [("A", "B", RT.FS, 0), ("B", "C", RT.FS, 0)],
    )
    _set(a["A"], CT.SNET, day(4))

    early = cpm.forward_pass(proj)
    assert early[a["A"].id] == (day(4), day(5))
    assert early[a["B"].id] == (day(6), day(7))
    assert early[a["C"].id] == (day(8), day(9))

    late = cpm.backward_pass(proj)
    assert late[a["A"].id] == (day(4), day(5))
    assert late[a["B"].id] == (day(6), day(7))
    assert late[a["C"].id] == (day(8), day(9))

    fl = cpm.floats(proj)
    assert all(fl[a[c].id][0] == 0 for c in ("A", "B", "C"))  # still a single critical chain


@pytest.mark.golden
def test_fnet_floors_the_finish_and_reflows_the_start():
    # Finish No Earlier Than day6: a 3-day activity must finish on day6, so it starts day4.
    proj, a = build_network([("A", 3)], [])
    _set(a["A"], CT.FNET, day(6))

    assert cpm.forward_pass(proj)[a["A"].id] == (day(4), day(6))
    assert cpm.backward_pass(proj)[a["A"].id] == (day(4), day(6))
    assert cpm.floats(proj)[a["A"].id][0] == 0


@pytest.mark.golden
def test_snlt_drives_negative_float():
    # Start No Later Than day1, but logic forces B to start day3 -> 2 days of negative float.
    proj, a = build_network([("A", 3), ("B", 3)], [("A", "B", RT.FS, 0)])
    _set(a["B"], CT.SNLT, day(1))

    early = cpm.forward_pass(proj)
    assert early[a["A"].id] == (day(0), day(2))  # forward unchanged (SNLT is backward-only)
    assert early[a["B"].id] == (day(3), day(5))

    late = cpm.backward_pass(proj)
    assert late[a["B"].id] == (day(1), day(3))   # LS capped at day1
    assert late[a["A"].id] == (day(-2), day(0))

    fl = cpm.floats(proj)
    assert fl[a["B"].id][0] == -2
    assert fl[a["A"].id][0] == -2


@pytest.mark.golden
def test_fnlt_caps_the_late_finish():
    # Finish No Later Than day1, logic finish is day2 -> 1 day negative float.
    proj, a = build_network([("A", 3)], [])
    _set(a["A"], CT.FNLT, day(1))

    assert cpm.forward_pass(proj)[a["A"].id] == (day(0), day(2))  # forward unchanged
    assert cpm.backward_pass(proj)[a["A"].id] == (day(-1), day(1))
    assert cpm.floats(proj)[a["A"].id][0] == -1


@pytest.mark.golden
def test_mso_pins_the_start():
    proj, a = build_network([("A", 3)], [])
    _set(a["A"], CT.MSO, day(4))

    assert cpm.forward_pass(proj)[a["A"].id] == (day(4), day(6))
    assert cpm.backward_pass(proj)[a["A"].id] == (day(4), day(6))
    assert cpm.floats(proj)[a["A"].id][0] == 0


@pytest.mark.golden
def test_mfo_before_logic_finish_forces_exact_negative_float():
    # The headline case: A(5)->B(5); B must finish on day7 (logic would be day9).
    # B is pulled to ES day3 (overriding logic), so A (which finishes day4) is 2 working days late.
    proj, a = build_network([("A", 5), ("B", 5)], [("A", "B", RT.FS, 0)])
    _set(a["B"], CT.MFO, day(7))
    i2c = id_to_code(a)

    early = cpm.forward_pass(proj)
    assert early[a["A"].id] == (day(0), day(4))
    assert early[a["B"].id] == (day(3), day(7))  # EF pinned to the MFO date

    late = cpm.backward_pass(proj)
    assert late[a["A"].id] == (day(-2), day(2))
    assert late[a["B"].id] == (day(3), day(7))

    fl = cpm.floats(proj)
    assert fl[a["A"].id][0] == -2   # exact negative float on the predecessor
    assert fl[a["B"].id][0] == 0

    # The negative-float predecessor is on the critical path (TF <= 0).
    paths = {tuple(i2c[i] for i in p) for p in cpm.critical_paths(proj)}
    assert ("A", "B") in paths


@pytest.mark.golden
def test_constraint_composed_with_holiday_calendar():
    # 5-day week, holiday Wed 2026-06-10. SNET on Mon 2026-06-08; the 5-day duration skips the
    # holiday and the weekend, finishing Mon 2026-06-15.
    proj, a = build_network(
        [("A", 5)], [],
        mask=FIVE_DAY,
        exceptions=[{"date": "2026-06-10", "working": False, "name": "Holiday"}],
    )
    _set(a["A"], CT.SNET, dt.date(2026, 6, 8))

    assert cpm.forward_pass(proj)[a["A"].id] == (dt.date(2026, 6, 8), dt.date(2026, 6, 15))
    assert cpm.floats(proj)[a["A"].id][0] == 0


@pytest.mark.golden
def test_finish_constraint_on_non_working_day_snaps_back():
    # MFO on a Saturday under a 5-day week: the activity must finish on the prior Friday (06-05),
    # so a 3-day activity occupies Wed/Thu/Fri 06-03..06-05.
    proj, a = build_network([("A", 3)], [], mask=FIVE_DAY)
    _set(a["A"], CT.MFO, dt.date(2026, 6, 6))  # 2026-06-06 is a Saturday

    assert cpm.forward_pass(proj)[a["A"].id] == (dt.date(2026, 6, 3), dt.date(2026, 6, 5))
    assert cpm.backward_pass(proj)[a["A"].id] == (dt.date(2026, 6, 3), dt.date(2026, 6, 5))
    assert cpm.floats(proj)[a["A"].id][0] == 0


@pytest.mark.golden
def test_non_binding_constraint_changes_nothing():
    # SNET earlier than B's logic start -> identical schedule to the unconstrained network.
    base, ba = build_network([("A", 3), ("B", 3)], [("A", "B", RT.FS, 0)])
    base_early = {c: cpm.forward_pass(base)[ba[c].id] for c in ("A", "B")}
    base_float = {c: cpm.floats(base)[ba[c].id] for c in ("A", "B")}

    proj, a = build_network([("A", 3), ("B", 3)], [("A", "B", RT.FS, 0)])
    _set(a["B"], CT.SNET, day(1))  # B's logic ES is day3, so this floor is inert

    assert {c: cpm.forward_pass(proj)[a[c].id] for c in ("A", "B")} == base_early
    assert {c: cpm.floats(proj)[a[c].id] for c in ("A", "B")} == base_float


# ----------------------------------------------------------------------------- property (Hypothesis)


@pytest.mark.property
@settings(max_examples=50, deadline=None)
@given(dur=st.integers(1, 10), offset=st.integers(0, 20))
def test_snet_implies_es_at_least_constraint(dur, offset):
    proj, a = build_network([("A", dur)], [])
    c = day(offset)
    _set(a["A"], CT.SNET, c)
    assert cpm.forward_pass(proj)[a["A"].id][0] >= c


@pytest.mark.property
@settings(max_examples=50, deadline=None)
@given(dur=st.integers(1, 10), offset=st.integers(0, 20))
def test_mso_implies_es_equals_constraint(dur, offset):
    proj, a = build_network([("A", dur)], [])
    c = day(offset)
    _set(a["A"], CT.MSO, c)
    assert cpm.forward_pass(proj)[a["A"].id][0] == c  # continuous calendar: c is a working day


@pytest.mark.property
@settings(max_examples=50, deadline=None)
@given(dur=st.integers(1, 10), offset=st.integers(0, 20))
def test_mfo_implies_ef_equals_constraint(dur, offset):
    proj, a = build_network([("A", dur)], [])
    c = day(offset + dur)
    _set(a["A"], CT.MFO, c)
    assert cpm.forward_pass(proj)[a["A"].id][1] == c  # reported finish pinned to the MFO date


@pytest.mark.property
@settings(max_examples=50, deadline=None)
@given(dur=st.integers(1, 8), gap=st.integers(1, 10))
def test_binding_mfo_yields_negative_total_float(dur, gap):
    proj, a = build_network([("A", dur), ("B", dur)], [("A", "B", RT.FS, 0)])
    logic_finish = 2 * dur - 1  # B's reported finish without any constraint
    _set(a["B"], CT.MFO, day(logic_finish - gap))  # earlier than logic -> infeasible by `gap`
    fl = cpm.floats(proj)
    assert min(tf for tf, _ff in fl.values()) < 0


@pytest.mark.property
@settings(max_examples=50, deadline=None)
@given(dur=st.integers(1, 8), back=st.integers(1, 12))
def test_non_binding_constraint_leaves_all_dates_unchanged(dur, back):
    base, ba = build_network([("A", dur), ("B", dur)], [("A", "B", RT.FS, 0)])
    base_e = {c: cpm.forward_pass(base)[ba[c].id] for c in ("A", "B")}
    base_f = {c: cpm.floats(base)[ba[c].id] for c in ("A", "B")}

    proj, a = build_network([("A", dur), ("B", dur)], [("A", "B", RT.FS, 0)])
    _set(a["B"], CT.SNET, day(-back))  # before the data date -> inert
    assert {c: cpm.forward_pass(proj)[a[c].id] for c in ("A", "B")} == base_e
    assert {c: cpm.floats(proj)[a[c].id] for c in ("A", "B")} == base_f


# ----------------------------------------------------------------------------- contract


@pytest.mark.contract
def test_constrained_schedule_is_deterministic():
    proj, a = build_network([("A", 5), ("B", 5)], [("A", "B", RT.FS, 0)])
    _set(a["B"], CT.MFO, day(7))
    r1 = cpm.compute(proj)
    r2 = cpm.compute(proj)
    assert r1.early == r2.early
    assert r1.late == r2.late
    assert r1.total_float == r2.total_float
    assert r1.provenance == r2.provenance


@pytest.mark.contract
def test_constraint_enforcement_never_mutates_a_baseline():
    import uuid

    proj, a = build_network([("A", 3), ("B", 3)], [("A", "B", RT.FS, 0)])
    _set(a["A"], CT.MSO, day(4))
    snapshot = {"activities": [{"code": "A"}]}
    baseline = M.BaselineVersion(
        id=uuid.uuid4(), project=proj, status="approved",
        snapshot=dict(snapshot), approvals=["pm"],
    )
    cpm.compute(proj)
    assert baseline.snapshot == snapshot


# ----------------------------------------------------------------------------- benchmark


@pytest.mark.benchmark
def test_constrained_recompute_10k_under_budget():
    n = 10_000
    proj, a = build_network(
        [(f"A{i}", 1) for i in range(n)],
        [(f"A{i}", f"A{i + 1}", RT.FS, 0) for i in range(n - 1)],
    )
    for i in range(n):  # constraint handling ON for every activity (worst case for the branch)
        _set(a[f"A{i}"], CT.SNET, day(-1))  # inert floor, but exercises the constraint path
    import time

    def _under_coverage():
        try:
            import coverage

            return coverage.Coverage.current() is not None
        except Exception:
            return False

    t0 = time.perf_counter()
    cpm.compute(proj)
    elapsed = time.perf_counter() - t0
    if not _under_coverage():
        assert elapsed < 0.200, f"constrained recompute took {elapsed * 1000:.0f}ms (budget 200ms)"
