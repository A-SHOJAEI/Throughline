"""Contract: deterministic provenance; the simulation reads the network and never mutates a
baseline or the authored durations. ADR 0001 / 0006 / 0008.

RED until scheduling_platform.sra is implemented.
"""
from __future__ import annotations

import uuid

import pytest

from _sra import RT, build_network
from scheduling_platform import models as M
from scheduling_platform import sra

pytestmark = pytest.mark.contract


def _net():
    proj, a = build_network([("A", 5), ("B", 4)], [("A", "B", RT.FS, 0)])
    dists = {a["A"].id: sra.Triangular(3, 5, 9), a["B"].id: sra.Triangular(2, 4, 6)}
    return proj, a, dists


def test_result_carries_provenance():
    proj, _a, dists = _net()
    res = sra.simulate(proj, dists, n=1_000, seed=9)
    prov = res.provenance
    assert prov
    assert prov.get("engine")
    assert prov.get("method")
    assert prov.get("iterations") == 1_000
    assert prov.get("seed") == 9
    assert res.iterations == 1_000
    assert res.seed == 9


def test_simulation_never_mutates_a_baseline_or_durations():
    proj, _a, dists = _net()
    snapshot = {"activities": [{"code": "A"}]}
    baseline = M.BaselineVersion(
        id=uuid.uuid4(), project=proj, status="approved",
        snapshot=dict(snapshot), approvals=["pm"],
    )
    original_durations = {x.id: x.duration_days for x in proj.activities}

    sra.simulate(proj, dists, n=500, seed=1)

    assert baseline.snapshot == snapshot  # ADR 0001
    # the simulator samples into a materialized copy; the authored durations are untouched
    assert {x.id: x.duration_days for x in proj.activities} == original_durations
