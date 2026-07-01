"""Edge cases: all four relationship types, a negative lag, and multiple calendars survive a
round-trip. RED until scheduling_platform.importer is implemented.

(Hard-constraint and out-of-sequence-progress round-trip are tracked as deferred items in
docs/reports/phase-0-exit.md rather than asserted here.)
"""
from __future__ import annotations

import datetime as dt

from _factory import build_project
from canonical_sig import relation_tuples
from scheduling_platform import importer
from scheduling_platform.models import ConstraintType as CT, RelationshipType as RT


def test_all_relationship_types_and_negative_lag_roundtrip(tmp_path):
    acts = [
        {
            "code": f"E{i}",
            "dur": 2,
            "start": dt.datetime(2026, 1, 1, 8, 0),
            "finish": dt.datetime(2026, 1, 3, 17, 0),
        }
        for i in range(5)
    ]
    rels = [
        (0, 1, RT.FS, 2),
        (1, 2, RT.SS, 0),
        (2, 3, RT.FF, -1),  # negative lag (a lead)
        (3, 4, RT.SF, 3),
    ]
    project = build_project("edge", acts, rels)
    out = tmp_path / "edge.xml"
    importer.export_schedule(project, "pmxml", out)
    reimported = importer.import_schedule(out)
    assert relation_tuples(reimported) == relation_tuples(project)


def test_multiple_calendars_roundtrip(tmp_path):
    cals = [("5-day", [True] * 5 + [False] * 2), ("6-day", [True] * 6 + [False])]
    acts = [
        {
            "code": "C0",
            "dur": 1,
            "start": dt.datetime(2026, 1, 1, 8, 0),
            "finish": dt.datetime(2026, 1, 1, 17, 0),
            "cal_idx": 0,
        },
        {
            "code": "C1",
            "dur": 1,
            "start": dt.datetime(2026, 1, 2, 8, 0),
            "finish": dt.datetime(2026, 1, 2, 17, 0),
            "cal_idx": 1,
        },
    ]
    project = build_project("cals", acts, [], calendars=cals)
    out = tmp_path / "cals.xml"
    importer.export_schedule(project, "pmxml", out)
    reimported = importer.import_schedule(out)
    masks = {c.name: tuple(c.workweek_mask) for c in reimported.calendars}
    assert masks.get("5-day") == (True,) * 5 + (False,) * 2
    assert masks.get("6-day") == (True,) * 6 + (False,)


def test_hard_constraint_roundtrip(tmp_path):
    # CPM's backward pass and DCMA check #5 depend on hard constraints surviving import/export.
    acts = [
        {"code": "HC1", "dur": 3, "start": dt.datetime(2026, 1, 1, 8, 0),
         "finish": dt.datetime(2026, 1, 3, 17, 0),
         "constraint_type": CT.MFO, "constraint_date": dt.date(2026, 1, 3)},
        {"code": "HC2", "dur": 2, "start": dt.datetime(2026, 1, 6, 8, 0),
         "finish": dt.datetime(2026, 1, 7, 17, 0)},
    ]
    project = build_project("hc", acts, [(0, 1, RT.FS, 0)])
    out = tmp_path / "hc.xml"
    importer.export_schedule(project, "pmxml", out)
    reimported = importer.import_schedule(out)
    hc1 = {a.source_code: a for a in reimported.activities}["HC1"]
    assert hc1.constraint_type is CT.MFO
    assert hc1.constraint_date == dt.date(2026, 1, 3)
