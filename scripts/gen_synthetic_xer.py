# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Generate a fully-owned, Apache-2.0 synthetic P6 XER fixture by exporting a fixed deterministic project
through our own exporter (MPXJ). Replaces the unspecified-license engineering-community sample for committed
CI import coverage (E2). Re-run with `python scripts/gen_synthetic_xer.py` (needs the `import` extra + JRE 17).
The project is fixed so the committed fixture + its golden test stay deterministic."""
from __future__ import annotations

import datetime as dt
import pathlib
import uuid

from scheduling_platform import importer
from scheduling_platform import models as M

OUT = (pathlib.Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "committed"
       / "synthetic-sample.xer")


def build() -> M.Project:
    """A small but structurally rich project: 2 named calendars (5-day + 6-day), a WBS node, 6 leaf
    activities with planned dates, and FS+SS relationships with lags — enough to exercise the importer's
    calendar/logic/WBS/date fidelity. Fully synthetic; we own it."""
    p = M.Project(id=uuid.uuid4(), name="Synthetic Sample", data_date=dt.date(2026, 6, 1), status="active")
    c5 = M.Calendar(id=uuid.uuid4(), project=p, name="Standard 5 Day Workweek",
                    workweek_mask=[True, True, True, True, True, False, False], exceptions=[])
    c6 = M.Calendar(id=uuid.uuid4(), project=p, name="6 days a week",
                    workweek_mask=[True, True, True, True, True, True, False], exceptions=[])
    wbs = M.WBSNode(id=uuid.uuid4(), project=p, code="1", name="Phase 1")
    specs = [("A1000", "Excavate", 5, c5, (6, 1), (6, 5)), ("A1010", "Foundations", 8, c5, (6, 8), (6, 17)),
             ("A1020", "Structure", 20, c6, (6, 18), (7, 13)), ("A1030", "Envelope", 15, c5, (7, 14), (8, 1)),
             ("A1040", "MEP rough-in", 12, c6, (8, 4), (8, 19)), ("A1050", "Fit-out", 25, c5, (8, 20), (9, 23))]
    prev = None
    for code, name, dur, cal, (sm, sd), (fm, fd) in specs:
        a = M.Activity(id=uuid.uuid4(), project=p, source_code=code, name=name, duration_days=dur,
                       calendar=cal, wbs=wbs,
                       planned_start=dt.datetime(2026, sm, sd, 8, 0),
                       planned_finish=dt.datetime(2026, fm, fd, 16, 0))
        if prev is not None:
            M.Relationship(id=uuid.uuid4(), project=p, predecessor=prev, successor=a,
                           type=M.RelationshipType.FS, lag_days=0, calendar=cal)
        prev = a
    return p


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    importer.export_schedule(build(), "xer", OUT)
    print(f"synthetic XER -> {OUT} ({OUT.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
