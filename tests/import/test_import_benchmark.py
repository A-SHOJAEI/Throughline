"""Benchmark: import a 10k+-activity schedule within budget.

Spec: import a 10k-activity schedule < 30 s (excluding cold JVM start). A 10k-activity PMXML is
generated once via the exporter, then imported and timed (the export warms the JVM first).
Marked slow + benchmark. RED until scheduling_platform.importer is implemented.
"""
from __future__ import annotations

import datetime as dt
import time

import pytest

from _factory import build_project
from scheduling_platform import importer
from scheduling_platform.models import RelationshipType

pytestmark = [pytest.mark.slow, pytest.mark.benchmark]

N = 10_000
IMPORT_BUDGET_S = 30.0


def _under_coverage() -> bool:
    try:
        import coverage

        return coverage.Coverage.current() is not None
    except Exception:
        return False


def test_import_10k_under_budget(tmp_path):
    acts = [
        {
            "code": f"A{i:05d}",
            "dur": 1,
            "start": dt.datetime(2026, 1, 1, 8, 0),
            "finish": dt.datetime(2026, 1, 1, 17, 0),
        }
        for i in range(N)
    ]
    rels = [(i, i + 1, RelationshipType.FS, 0) for i in range(N - 1)]
    project = build_project("bench", acts, rels)

    big = tmp_path / "big.xml"
    importer.export_schedule(project, "pmxml", big)  # build the 10k fixture (also warms the JVM)

    start = time.perf_counter()
    reimported = importer.import_schedule(big)
    elapsed = time.perf_counter() - start

    assert len(reimported.activities) >= N
    if not _under_coverage():
        assert elapsed < IMPORT_BUDGET_S, f"import took {elapsed:.1f}s (budget {IMPORT_BUDGET_S}s)"
