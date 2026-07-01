"""Contract: determinism, no baseline mutation, and provenance on the kernel output
(ADR 0001 / 0006 / 0008). RED until scheduling_platform.cpm is implemented.
"""
from __future__ import annotations

import uuid

import pytest

from _cpm import build_network
from scheduling_platform import cpm
from scheduling_platform import models as M
from scheduling_platform.models import RelationshipType as RT

pytestmark = pytest.mark.contract


def _net():
    return build_network(
        [("A", 3), ("B", 2), ("C", 4)],
        [("A", "B", RT.FS, 0), ("B", "C", RT.FS, 1)],
    )


def test_identical_input_gives_identical_output():
    proj, _ = _net()
    r1 = cpm.compute(proj)
    r2 = cpm.compute(proj)
    assert r1.early == r2.early
    assert r1.late == r2.late
    assert r1.total_float == r2.total_float
    assert r1.provenance == r2.provenance  # provenance must be deterministic (no wall-clock)


def test_kernel_never_mutates_a_baseline():
    proj, _ = _net()
    snapshot = {"activities": [{"code": "A"}]}
    baseline = M.BaselineVersion(
        id=uuid.uuid4(), project=proj, status="approved",
        snapshot=dict(snapshot), approvals=["pm"],
    )
    cpm.compute(proj)  # operates on the working network, never the approved baseline
    assert baseline.snapshot == snapshot


def test_output_carries_provenance():
    proj, _ = _net()
    prov = cpm.compute(proj).provenance
    assert prov
    assert "engine" in prov
    assert prov.get("activity_count") == 3
