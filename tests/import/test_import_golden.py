"""Golden: importing the committed Engineering-Community XER yields known canonical values.

Per docs/specs/import-mpxj.md. RED until scheduling_platform.importer is implemented.
"""
from __future__ import annotations

import pathlib

import pytest

from canonical_sig import relation_tuples
from scheduling_platform import importer

pytestmark = pytest.mark.golden

XER = (
    pathlib.Path(__file__).resolve().parent.parent
    / "fixtures"
    / "committed"
    / "engineering-community-primavera-sample.xer"
)


def test_xer_golden():
    if not XER.exists():
        pytest.skip("opt-in fixture (unspecified license) — see tests/fixtures/committed/SOURCES.md; "
                    "committed import coverage is tests/import/test_import_synthetic.py")
    project = importer.import_schedule(XER)

    # exact activity count (the spec names 55 for this sample)
    assert len(project.activities) == 55

    # a named relationship's type + lag survive (FS, zero lag)
    assert ("REARCH01", "REARCH02", "FS", 0) in relation_tuples(project)

    # WBS hierarchy: a single root "KH 10" with three children (RE / RD / LS), depth 1
    codes = {n.code for n in project.wbs_nodes}
    assert codes == {"KH 10", "KH 10.RE", "KH 10.RD", "KH 10.LS"}
    roots = [n for n in project.wbs_nodes if n.parent is None]
    assert len(roots) == 1 and roots[0].code == "KH 10"
    assert sum(1 for n in project.wbs_nodes if n.parent is not None and n.parent.code == "KH 10") == 3

    # calendar non-working days
    cals = {c.name: c for c in project.calendars}
    std = cals["Standard 5 Day Workweek"]
    assert list(std.workweek_mask) == [True, True, True, True, True, False, False]
    six = cals["6 days a week"]
    assert not six.workweek_mask[6]  # Sunday non-working (the calendar's non-working day)
    assert len(six.exceptions) == 5  # the 5 calendar exceptions are captured
    # polarity guard: these exceptions are WORKING-day overrides (working=True), not holidays
    assert all(e.get("working") is True for e in six.exceptions)
