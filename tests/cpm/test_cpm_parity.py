"""Parity (headline trust test): the kernel's computed start dates match the dates a reference tool
(P6 / MS Project) stored, within working-day tolerance, on the committed fixtures.

Phase 1.5 raises the bar to >=98% (from M1's >=90%) now that hard constraints are enforced, and
adds a deliberately CONSTRAINED fixture so parity actually exercises constraint handling — the
committed P6 XER and MS-Project fixtures are pure-ASAP schedules (no date constraints), so they
were already ~100% and prove only that enforcement does not regress unconstrained logic. The
constrained MSPDI fixture (4 binding SNET constraints) is the one that is RED until enforcement.

Needs the JVM (imports via MPXJ).
"""
from __future__ import annotations

import pathlib

import pytest

from scheduling_platform import cpm, importer

COMMITTED = pathlib.Path(__file__).resolve().parent.parent / "fixtures" / "committed"
XER = COMMITTED / "engineering-community-primavera-sample.xer"
CONSTRAINED_MSPDI = COMMITTED / "mspdi-snet-constraints.xml"  # 20 tasks, 4 SNET (MPXJ legacy/sample.xml)
# sample1.mpx is intentionally excluded from working-time parity: its stored dates were computed on
# a continuous (7-day) basis that is inconsistent with its own declared 5-day working week (e.g. a
# Saturday start), so once the importer correctly links the 5-day calendar a working-time CPM cannot
# (and should not) reproduce them. It stays covered by the import round-trip tests; the MPP and MSPDI
# fixtures below exercise the MS-Project read paths.
MS_PROJECT_FIXTURES = [
    COMMITTED / "Xtask-dates-project2003-mpp8.mpp",
    COMMITTED / "caltest.xml",
]

PARITY_BAR = 0.98


def _start_date_parity(project) -> tuple[int, int]:
    """(#leaf starts within +/-1 day of the reference, #leaves). Summary tasks are derived rollups."""
    early = cpm.forward_pass(project)
    summary_codes = {n.name for n in project.wbs_nodes}
    leaves = [
        a
        for a in project.activities
        if a.source_code not in summary_codes and a.planned_start is not None
    ]
    within = sum(1 for a in leaves if abs((early[a.id][0] - a.planned_start.date()).days) <= 1)
    return within, len(leaves)


def test_cpm_start_dates_match_p6_within_tolerance():
    if not XER.exists():
        pytest.skip("opt-in P6 fixture (unspecified license) — the Primavera-parity check needs the real "
                    "P6-computed dates; see tests/fixtures/committed/SOURCES.md")
    within, total = _start_date_parity(importer.import_schedule(XER))
    assert total, "no leaf activities with planned starts to compare"
    fraction = within / total
    assert fraction >= PARITY_BAR, f"only {fraction:.0%} of P6 leaf starts matched within tolerance"


def test_cpm_matches_reference_on_constrained_schedule():
    # 4 binding SNET constraints: an ASAP kernel mis-dates them (RED ~88%); enforcement matches MSP.
    within, total = _start_date_parity(importer.import_schedule(CONSTRAINED_MSPDI))
    assert total, "no leaf activities with planned starts to compare"
    fraction = within / total
    assert fraction >= PARITY_BAR, (
        f"only {fraction:.0%} of constrained-schedule starts matched within tolerance"
    )


@pytest.mark.parametrize("path", MS_PROJECT_FIXTURES, ids=lambda p: p.name)
def test_cpm_start_dates_match_ms_project_fixtures(path):
    within, total = _start_date_parity(importer.import_schedule(path))
    assert total, f"no leaf activities with planned starts in {path.name}"
    fraction = within / total
    assert fraction >= PARITY_BAR, f"only {fraction:.0%} of {path.name} starts matched within tolerance"
