"""Constraint-aware MC + edge/guard coverage (added during GREEN to exercise the constraint
branches and defensive paths the spec's example tests did not reach).

The headline check: with fixed (point-mass) durations the simulator is deterministic and must
reproduce `cpm.compute` exactly for every constraint type — finish and criticality (TF <= 0).
"""
from __future__ import annotations

import datetime as dt
import uuid

import numpy as np
import pytest

from _sra import EPOCH, RT, build_network, day
from scheduling_platform import cpm
from scheduling_platform import models as M
from scheduling_platform import sra
from scheduling_platform.models import ConstraintType as CT


@pytest.mark.golden
@pytest.mark.parametrize(
    "ctype, code, offset",
    [
        (CT.SNET, "A", 8),
        (CT.FNET, "A", 12),
        (CT.MSO, "A", 8),
        (CT.MFO, "B", 7),
        (CT.SNLT, "B", 1),
        (CT.FNLT, "B", 3),
    ],
)
def test_sra_reproduces_cpm_on_each_constraint(ctype, code, offset):
    proj, a = build_network([("A", 5), ("B", 5)], [("A", "B", RT.FS, 0)])
    a[code].constraint_type = ctype
    a[code].constraint_date = day(offset)
    expected = cpm.compute(proj)  # deterministic oracle (fixed durations)

    dists = {a["A"].id: sra.Empirical((5,)), a["B"].id: sra.Empirical((5,))}
    res = sra.simulate(proj, dists, n=400, seed=1)

    assert res.percentiles[10] == expected.project_finish
    assert res.percentiles[90] == expected.project_finish
    for aid in (a["A"].id, a["B"].id):
        assert res.criticality[aid] == (1.0 if aid in expected.critical else 0.0)


@pytest.mark.golden
@pytest.mark.parametrize("rtype, lag", [(RT.FS, 0), (RT.SS, 2), (RT.FF, 1), (RT.SF, 4)])
def test_sra_reproduces_cpm_on_each_relationship_type(rtype, lag):
    proj, a = build_network([("A", 5), ("B", 3)], [("A", "B", rtype, lag)])
    expected = cpm.compute(proj)  # deterministic oracle (fixed durations)
    dists = {a["A"].id: sra.Empirical((5,)), a["B"].id: sra.Empirical((3,))}
    res = sra.simulate(proj, dists, n=300, seed=1)
    assert res.percentiles[10] == expected.project_finish == res.percentiles[90]
    for aid in (a["A"].id, a["B"].id):
        assert res.criticality[aid] == (1.0 if aid in expected.critical else 0.0)


FIVE_DAY = [True] * 5 + [False] * 2  # Mon-Fri working


@pytest.mark.golden
@pytest.mark.parametrize(
    "ctype, code, cdate",
    [
        (CT.SNET, "A", dt.date(2026, 6, 7)),   # Sunday -> next working Mon 06-08
        (CT.MSO, "A", dt.date(2026, 6, 6)),    # Saturday -> Mon 06-08
        (CT.MFO, "B", dt.date(2026, 6, 20)),   # Saturday -> prev working Fri 06-19
        (CT.FNLT, "B", dt.date(2026, 6, 21)),  # Sunday -> Fri 06-19
    ],
)
def test_sra_matches_cpm_with_constraint_on_non_working_day(ctype, code, cdate):
    # A 5-day calendar with a constraint date on a weekend: the simulator must snap it exactly as the
    # kernel does (starts forward, finishes back), so SRA still reproduces cpm.compute.
    proj, a = build_network([("A", 5), ("B", 5)], [("A", "B", RT.FS, 0)], mask=FIVE_DAY)
    a[code].constraint_type = ctype
    a[code].constraint_date = cdate
    expected = cpm.compute(proj)

    dists = {a["A"].id: sra.Empirical((5,)), a["B"].id: sra.Empirical((5,))}
    res = sra.simulate(proj, dists, n=300, seed=1)

    assert res.percentiles[10] == expected.project_finish == res.percentiles[90]
    for aid in (a["A"].id, a["B"].id):
        assert res.criticality[aid] == (1.0 if aid in expected.critical else 0.0)


def test_missing_distribution_uses_authored_duration():
    proj, a = build_network([("A", 5), ("B", 4)], [("A", "B", RT.FS, 0)])
    res = sra.simulate(proj, {a["A"].id: sra.Empirical((5,))}, n=200, seed=0)  # B has no dist
    assert res.percentiles[50] == cpm.compute(proj).project_finish  # B falls back to authored 4


def test_empirical_weights_bias_the_sampling():
    proj, a = build_network([("A", 5)], [])
    res = sra.simulate(proj, {a["A"].id: sra.Empirical((1, 9), weights=(0.1, 0.9))}, n=5_000, seed=0)
    assert (res.percentiles[50] - EPOCH).days == 9  # 90% mass at 9


def test_betapert_degenerate_point_mass():
    proj, a = build_network([("A", 5)], [])
    res = sra.simulate(proj, {a["A"].id: sra.BetaPert(5, 5, 5)}, n=500, seed=0)
    assert (res.percentiles[50] - EPOCH).days == 5


def test_multi_calendar_network_is_rejected():
    proj, a = build_network([("A", 5), ("B", 4)], [("A", "B", RT.FS, 0)])
    a["B"].calendar = M.Calendar(
        id=uuid.uuid4(), project=proj, name="five-day",
        workweek_mask=[True] * 5 + [False] * 2, exceptions=[],
    )
    with pytest.raises(NotImplementedError):
        sra.simulate(proj, {a["A"].id: sra.Empirical((5,)), a["B"].id: sra.Empirical((4,))}, n=10, seed=0)


def test_gaussian_copula_handles_non_positive_definite_matrix():
    bad = np.array([[1.0, 0.9, 0.9], [0.9, 1.0, -0.9], [0.9, -0.9, 1.0]])  # not PD
    samples = sra.gaussian_copula(bad, n=2_000, seed=0)
    assert samples.shape == (2_000, 3)
    assert np.all(np.isfinite(samples))
