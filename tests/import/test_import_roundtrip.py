"""Round-trip fidelity (headline) + import well-formedness, per committed schedule fixture.

import -> canonical -> export PMXML -> re-import must be lossless on: source codes, relationship
type + lag (days), calendar working-week, planned dates (to the day), and WBS structure.
(Exact WBS code strings are checked in the golden test; PMXML re-derives them on export, so the
round-trip asserts WBS *structure*.)

RED until scheduling_platform.importer is implemented.
"""
from __future__ import annotations

import pathlib
import uuid

import pytest

from canonical_sig import relation_tuples, source_codes, wbs_structure
from scheduling_platform import importer

COMMITTED = pathlib.Path(__file__).resolve().parent.parent / "fixtures" / "committed"
SCHEDULE_FIXTURES = [
    "synthetic-sample.xer",            # owned, Apache-2.0 (replaces the unspecified-license XER; E2)
    "Xtask-dates-project2003-mpp8.mpp",
    "caltest.xml",
    "sample1.mpx",
]


@pytest.fixture(params=SCHEDULE_FIXTURES)
def fixture_path(request):
    path = COMMITTED / request.param
    if not path.exists():
        pytest.skip(f"missing committed fixture {path}")
    return path


def _calendar_masks(project):
    return {c.name: tuple(c.workweek_mask) for c in project.calendars}


def _dates_to_day(project):
    # Summary-task dates are derived rollups that any scheduler recomputes from children, so we
    # compare only the authored planned dates of leaf activities.
    summary_codes = {n.name for n in project.wbs_nodes}
    out = {}
    for a in project.activities:
        if a.source_code in summary_codes:
            continue
        out[a.source_code] = (
            a.planned_start.date() if a.planned_start else None,
            a.planned_finish.date() if a.planned_finish else None,
        )
    return out


def test_roundtrip_lossless(fixture_path, tmp_path):
    original = importer.import_schedule(fixture_path)
    out = tmp_path / "roundtrip.xml"
    importer.export_schedule(original, "pmxml", out)
    reimported = importer.import_schedule(out)

    assert source_codes(reimported) == source_codes(original)
    assert relation_tuples(reimported) == relation_tuples(original)  # type + lag (days)
    assert _calendar_masks(reimported) == _calendar_masks(original)
    assert _dates_to_day(reimported) == _dates_to_day(original)
    assert wbs_structure(reimported) == wbs_structure(original)
    # the stored network version hash is stable across a lossless round-trip
    assert importer.network_version_hash(reimported) == importer.network_version_hash(original)


def test_import_well_formed(fixture_path):
    project = importer.import_schedule(fixture_path)

    ids = [a.id for a in project.activities]
    assert all(isinstance(i, uuid.UUID) for i in ids)  # internal UUID assigned
    assert len(ids) == len(set(ids))  # unique

    codes = [a.source_code for a in project.activities]
    assert all(codes)  # preserved, non-null
    assert len(codes) == len(set(codes))  # unique

    members = {id(a) for a in project.activities}
    for r in project.relationships:  # no orphan logic — both endpoints are project activities
        assert id(r.predecessor) in members
        assert id(r.successor) in members
