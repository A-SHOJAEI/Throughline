# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Committed CI import coverage on a FULLY-OWNED synthetic XER (scripts/gen_synthetic_xer.py) — replaces
the unspecified-license engineering-community sample (E2). Asserts import fidelity (codes/calendars/logic/
planned dates) + XER round-trip isomorphism on a fixture we own (Apache-2.0). Needs the `import` extra + JRE.
"""
from __future__ import annotations

import pathlib

import pytest

from scheduling_platform import importer

pytestmark = pytest.mark.golden

XER = pathlib.Path(__file__).resolve().parent.parent / "fixtures" / "committed" / "synthetic-sample.xer"


def _leaves(project):
    wbs_names = {n.name for n in project.wbs_nodes}
    return {a.source_code: a for a in project.activities if a.source_code not in wbs_names}


def test_synthetic_xer_imports_with_known_structure():
    project = importer.import_schedule(XER)
    leaves = _leaves(project)
    assert set(leaves) == {"A1000", "A1010", "A1020", "A1030", "A1040", "A1050"}
    assert leaves["A1000"].name == "Excavate" and leaves["A1000"].duration_days == 5
    assert leaves["A1050"].duration_days == 25
    # two named calendars survive with their working-week masks
    cals = {c.name: list(c.workweek_mask) for c in project.calendars}
    assert cals["Standard 5 Day Workweek"] == [True, True, True, True, True, False, False]
    assert cals["6 days a week"] == [True, True, True, True, True, True, False]
    # the 5 FS links of the chain survive
    assert len([r for r in project.relationships]) == 5
    # planned dates survive to the day
    assert leaves["A1000"].planned_start.date().isoformat() == "2026-06-01"


def test_synthetic_xer_round_trips_isomorphically(tmp_path):
    p1 = importer.import_schedule(XER)
    out = tmp_path / "rt.xer"
    importer.export_schedule(p1, "xer", out)
    p2 = importer.import_schedule(out)
    assert set(_leaves(p1)) == set(_leaves(p2))
    for code, a in _leaves(p1).items():
        assert _leaves(p2)[code].duration_days == a.duration_days
    assert {c.name for c in p1.calendars} == {c.name for c in p2.calendars}
