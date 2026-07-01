"""Golden CPM cases with hand-worked oracles (docs/specs/cpm-kernel.md).

Convention (the instant / working-time model the spec's formulas imply):
- ES/EF/LS/LF are reported as dates to the working day. EF (and LF) are the activity's LAST
  working day (inclusive); internally EF = ES + duration working days.
- Forward: ES_j = max over preds of {FS: EF_i+lag, SS: ES_i+lag, FF: EF_i+lag-d_j, SF: ES_i+lag-d_j}.
- TF = LS - ES (working days); critical <=> TF == 0; FF = min(ES_succ - EF - lag) over FS succs.

RED until scheduling_platform.cpm is implemented.
"""
from __future__ import annotations

import datetime as dt

import pytest

from _cpm import FIVE_DAY, build_network, day, id_to_code
from scheduling_platform import cpm
from scheduling_platform.models import RelationshipType as RT

pytestmark = pytest.mark.golden


def test_textbook_aon_fs_forward_backward_floats_and_critical_path():
    # Classic AON: A->B, A->C, B->D, C->D, D->E (all FS, lag 0), continuous calendar.
    proj, a = build_network(
        [("A", 3), ("B", 4), ("C", 2), ("D", 5), ("E", 1)],
        [("A", "B", RT.FS, 0), ("A", "C", RT.FS, 0), ("B", "D", RT.FS, 0),
         ("C", "D", RT.FS, 0), ("D", "E", RT.FS, 0)],
    )
    i2c = id_to_code(a)

    early = cpm.forward_pass(proj)
    assert early[a["A"].id] == (day(0), day(2))
    assert early[a["B"].id] == (day(3), day(6))
    assert early[a["C"].id] == (day(3), day(4))
    assert early[a["D"].id] == (day(7), day(11))
    assert early[a["E"].id] == (day(12), day(12))

    late = cpm.backward_pass(proj)
    assert late[a["A"].id] == (day(0), day(2))
    assert late[a["C"].id] == (day(5), day(6))  # C can slip 2 working days
    assert late[a["D"].id] == (day(7), day(11))
    assert late[a["E"].id] == (day(12), day(12))

    fl = cpm.floats(proj)
    assert fl[a["A"].id] == (0, 0)
    assert fl[a["B"].id] == (0, 0)
    assert fl[a["C"].id] == (2, 2)
    assert fl[a["D"].id] == (0, 0)
    assert fl[a["E"].id] == (0, 0)

    paths = {tuple(i2c[i] for i in p) for p in cpm.critical_paths(proj)}
    assert paths == {("A", "B", "D", "E")}

    assert {i2c[i] for i in cpm.near_critical(proj, 2)} == {"C"}  # 0 < TF <= 2, excludes critical


def test_start_to_start_lag():
    proj, a = build_network([("A", 5), ("B", 3)], [("A", "B", RT.SS, 2)])
    early = cpm.forward_pass(proj)
    assert early[a["A"].id] == (day(0), day(4))
    assert early[a["B"].id] == (day(2), day(4))  # ES_B = ES_A + lag = 2


def test_finish_to_finish_lag():
    proj, a = build_network([("A", 5), ("B", 3)], [("A", "B", RT.FF, 1)])
    early = cpm.forward_pass(proj)
    assert early[a["A"].id] == (day(0), day(4))
    assert early[a["B"].id] == (day(3), day(5))  # EF_B = EF_A + lag = 6 (instant) -> last day idx5


def test_start_to_finish_lag():
    proj, a = build_network([("A", 5), ("B", 3)], [("A", "B", RT.SF, 4)])
    early = cpm.forward_pass(proj)
    assert early[a["A"].id] == (day(0), day(4))
    assert early[a["B"].id] == (day(1), day(3))  # EF_B = ES_A + lag = 4 (instant) -> last day idx3


def test_negative_lag_lead():
    # FS lag -1: the successor leads by one working day (starts on the predecessor's last day).
    proj, a = build_network([("A", 4), ("B", 3)], [("A", "B", RT.FS, -1)])
    early = cpm.forward_pass(proj)
    assert early[a["A"].id] == (day(0), day(3))
    assert early[a["B"].id] == (day(3), day(5))  # ES_B = EF_A(instant 4) + (-1) = 3


def test_holiday_and_weekend_shift_dependents():
    # 5-day calendar, project starts Mon 2026-06-01, with Wed 2026-06-03 a holiday.
    proj, a = build_network(
        [("A", 3), ("B", 2)],
        [("A", "B", RT.FS, 0)],
        mask=FIVE_DAY,
        exceptions=[{"date": "2026-06-03", "working": False, "name": "Holiday"}],
    )
    early = cpm.forward_pass(proj)
    # A occupies Mon 06-01, Tue 06-02, (skip holiday Wed 06-03), Thu 06-04
    assert early[a["A"].id] == (dt.date(2026, 6, 1), dt.date(2026, 6, 4))
    # B occupies Fri 06-05, (skip Sat/Sun), Mon 06-08
    assert early[a["B"].id] == (dt.date(2026, 6, 5), dt.date(2026, 6, 8))


def test_two_simultaneous_critical_paths():
    # A(2)->C(1)->END(1) and B(3)->END(1): both routes to END have length 3 -> both critical.
    proj, a = build_network(
        [("A", 2), ("B", 3), ("C", 1), ("END", 1)],
        [("A", "C", RT.FS, 0), ("C", "END", RT.FS, 0), ("B", "END", RT.FS, 0)],
    )
    i2c = id_to_code(a)
    fl = cpm.floats(proj)
    assert all(fl[a[c].id][0] == 0 for c in ("A", "B", "C", "END"))  # every activity critical
    paths = {tuple(i2c[i] for i in p) for p in cpm.critical_paths(proj)}
    assert paths == {("A", "C", "END"), ("B", "END")}
