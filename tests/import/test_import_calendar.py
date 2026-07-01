"""Calendar fidelity: imported calendars' working week + exceptions match the source.

Per docs/specs/import-mpxj.md — "dates recomputed under each activity's own calendar match the
source dates (this is where naive importers fail)." Here we assert the calendar definitions
themselves survive import. RED until scheduling_platform.importer is implemented.
"""
from __future__ import annotations

import pathlib

import pytest

from scheduling_platform import importer

XER = (
    pathlib.Path(__file__).resolve().parent.parent
    / "fixtures"
    / "committed"
    / "engineering-community-primavera-sample.xer"
)


def test_xer_calendar_fidelity():
    if not XER.exists():
        pytest.skip("opt-in fixture (unspecified license) — see tests/fixtures/committed/SOURCES.md; "
                    "committed calendar coverage is tests/import/test_import_synthetic.py")
    project = importer.import_schedule(XER)
    cals = {c.name: c for c in project.calendars}
    assert set(cals) == {"Standard 5 Day Workweek", "6 days a week"}

    # 5-day calendar: Mon-Fri working, Sat + Sun non-working, no exceptions.
    std = cals["Standard 5 Day Workweek"]
    assert list(std.workweek_mask) == [True, True, True, True, True, False, False]
    assert std.exceptions == []

    # 6-day calendar: Mon-Sat working, Sun non-working, with 5 holiday exceptions.
    six = cals["6 days a week"]
    assert list(six.workweek_mask) == [True, True, True, True, True, True, False]
    assert len(six.exceptions) == 5
