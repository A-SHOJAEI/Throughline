"""Contract: the 14 thresholds are pinned to their canonical values (a silent drift fails this
test), and the report carries provenance per check (which rule, which offenders, when).
ADR 0006 (compliance first-class, fixed thresholds) / ADR 0008. RED until scheduling_platform.dcma.
"""
from __future__ import annotations

import uuid

import pytest

from _dcma import CHECK_NAMES, EPOCH, clean_chain
from scheduling_platform import dcma
from scheduling_platform import models as M

pytestmark = pytest.mark.contract


def test_thresholds_are_the_canonical_dcma_values():
    # Pinned by spec (docs/specs/dcma14-validator.md §"14 checks"). Do not change without an ADR.
    assert dcma.THRESHOLDS == {
        "logic": 0.05,                 # <= 5% missing predecessor/successor
        "leads": 0.0,                  # = 0% negative lag
        "lags": 0.05,                  # <= 5% positive lag
        "relationship_types": 0.90,    # >= 90% FS
        "hard_constraints": 0.05,      # <= 5%
        "high_float": 0.05,            # <= 5% with TF > 44 working days
        "negative_float": 0.0,         # = 0%
        "high_duration": 0.05,         # <= 5% with duration > 44 working days
        "invalid_dates": 0,            # = 0 (count)
        "resources": 1.0,              # = 100% assigned when resource-loaded
        "missed_tasks": 0.05,          # <= 5%
        "cpli": 0.95,                  # >= 0.95
        "bei": 0.95,                   # >= 0.95
        "critical_path_test": True,    # must pass
    }
    assert dcma.HIGH_FLOAT_DAYS == 44
    assert dcma.HIGH_DURATION_DAYS == 44


def test_report_carries_provenance_and_per_check_rules():
    proj, _ = clean_chain()
    report = dcma.assess(proj)

    assert report.provenance
    assert report.provenance.get("engine")
    assert report.provenance.get("status_date") == EPOCH.isoformat()
    assert report.provenance.get("activity_count") == len(proj.activities)

    for name in CHECK_NAMES:
        check = report.checks[name]
        assert check.name == name
        assert check.threshold == dcma.THRESHOLDS[name]      # each check records the rule it enforces
        assert isinstance(check.offenders, list)              # and the offending elements
        assert isinstance(check.passed, bool)


def test_gao_best_practices_rollup_present():
    proj, _ = clean_chain()
    report = dcma.assess(proj)
    assert isinstance(report.gao, dict)
    assert report.gao, "GAO best-practices rollup must be produced"


def test_assessment_is_deterministic():
    proj, _ = clean_chain()
    r1 = dcma.assess(proj)
    r2 = dcma.assess(proj)
    assert r1.passed == r2.passed
    assert r1.provenance == r2.provenance  # provenance must be wall-clock-free
    assert r1.gao == r2.gao
    for name in CHECK_NAMES:
        a, b = r1.checks[name], r2.checks[name]
        assert (a.value, a.passed, a.offenders) == (b.value, b.passed, b.offenders)


def test_assessment_never_mutates_a_baseline():
    proj, _ = clean_chain()
    snapshot = {"activities": [{"code": "A0"}]}
    baseline = M.BaselineVersion(
        id=uuid.uuid4(), project=proj, status="approved",
        snapshot=dict(snapshot), approvals=["pm"],
    )
    dcma.assess(proj)  # reads the network only (ADR 0001)
    assert baseline.snapshot == snapshot
