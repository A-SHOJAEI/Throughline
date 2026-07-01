"""Baseline-vs-current schedule diff (the deferred cpm.diff, specced + built now). Golden change set,
property invariants, and the read-only contract. RED until cpm.diff exists.
"""
from __future__ import annotations

import pytest

from _cpm import build_network, day
from scheduling_platform import cpm
from scheduling_platform.models.enums import ConstraintType, RelationshipType

FS = RelationshipType.FS
SS = RelationshipType.SS


@pytest.mark.golden
def test_golden_change_set():
    baseline, _ = build_network(
        [("A", 5), ("B", 3), ("C", 4), ("E", 2)],
        [("A", "B", FS, 0), ("B", "C", FS, 0), ("A", "E", FS, 0)],
    )
    current, by = build_network(
        [("A", 7), ("B", 3), ("C", 4), ("D", 6)],
        [("A", "B", SS, 0), ("B", "C", FS, 3), ("B", "D", FS, 0)],
    )
    by["B"].constraint_type = ConstraintType.SNET   # a new hard constraint on B
    by["B"].constraint_date = day(12)

    d = cpm.diff(baseline, current)

    assert d.added_activities == ["D"]
    assert d.removed_activities == ["E"]
    assert d.duration_changes == [{"code": "A", "baseline": 5, "current": 7}]
    assert [c["code"] for c in d.constraint_changes] == ["B"]
    assert {"predecessor": "A", "successor": "B", "from": "FS", "to": "SS"} in d.logic_retyped
    assert {"predecessor": "B", "successor": "C", "from": 0, "to": 3} in d.lag_changes
    assert {"predecessor": "A", "successor": "E", "type": "FS", "lag": 0} in d.logic_removed
    assert {"predecessor": "B", "successor": "D", "type": "FS", "lag": 0} in d.logic_added
    # A's early finish shifts +2 working days from the duration change (A starts at offset 0 either way)
    a = next(s for s in d.date_shifts if s["code"] == "A")
    assert a["ef_shift_wd"] == 2


@pytest.mark.property
def test_diff_against_itself_is_empty():
    p, _ = build_network([("A", 5), ("B", 3)], [("A", "B", FS, 0)])
    assert cpm.diff(p, p).is_empty


@pytest.mark.property
def test_a_single_change_is_reported_and_nothing_else():
    baseline, _ = build_network([("A", 5), ("B", 3)], [("A", "B", FS, 0)])
    current, _ = build_network([("A", 5), ("B", 8)], [("A", "B", FS, 0)])   # only B's duration changed
    d = cpm.diff(baseline, current)
    assert d.duration_changes == [{"code": "B", "baseline": 3, "current": 8}]
    assert d.added_activities == [] and d.removed_activities == []
    assert d.logic_added == [] and d.logic_removed == [] and d.logic_retyped == [] and d.lag_changes == []
    assert d.constraint_changes == []


@pytest.mark.contract
def test_baseline_and_current_are_never_mutated():
    baseline, b_by = build_network([("A", 5), ("B", 3), ("C", 4)], [("A", "B", FS, 0), ("B", "C", FS, 0)])
    current, _ = build_network([("A", 9), ("B", 3)], [("A", "B", SS, 2)])
    before = {a.source_code: a.duration_days for a in baseline.activities}
    before_rels = len(baseline.relationships)
    cpm.diff(baseline, current)
    assert {a.source_code: a.duration_days for a in baseline.activities} == before   # read-only
    assert len(baseline.relationships) == before_rels
