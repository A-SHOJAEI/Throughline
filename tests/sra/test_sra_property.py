"""Property invariants for the Monte Carlo SRA (Hypothesis + fixed-network statistical checks).

RED until scheduling_platform.sra is implemented.
"""
from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from _sra import EPOCH, RT, build_network
from scheduling_platform import sra

pytestmark = pytest.mark.property


@st.composite
def sra_problem(draw):
    n = draw(st.integers(min_value=2, max_value=5))
    acts = [(f"A{i}", draw(st.integers(min_value=1, max_value=8))) for i in range(n)]
    edges = [(f"A{i}", f"A{i + 1}", RT.FS, 0) for i in range(n - 1)]  # connected chain
    proj, a = build_network(acts, edges)
    dists = {}
    for code, _dur in acts:
        lo = draw(st.integers(min_value=1, max_value=5))
        mode = lo + draw(st.integers(min_value=0, max_value=3))
        hi = mode + draw(st.integers(min_value=0, max_value=4))
        dists[a[code].id] = sra.Triangular(lo, mode, hi)
    return proj, dists


@settings(max_examples=25, deadline=None)
@given(sra_problem())
def test_percentiles_are_monotone(problem):
    proj, dists = problem
    p = sra.simulate(proj, dists, n=600, seed=11).percentiles
    assert p[10] <= p[50] <= p[80] <= p[90]


@settings(max_examples=25, deadline=None)
@given(sra_problem())
def test_criticality_in_unit_interval(problem):
    proj, dists = problem
    res = sra.simulate(proj, dists, n=600, seed=12)
    assert set(res.criticality) == {a.id for a in proj.activities}
    for ci in res.criticality.values():
        assert 0.0 <= ci <= 1.0


def test_fixed_seed_is_bit_reproducible():
    proj, a = build_network(
        [("A", 5), ("B", 4), ("C", 3)], [("A", "C", RT.FS, 0), ("B", "C", RT.FS, 0)]
    )
    dists = {
        a["A"].id: sra.Triangular(3, 5, 9),
        a["B"].id: sra.BetaPert(2, 4, 7),
        a["C"].id: sra.Triangular(1, 3, 5),
    }
    r1 = sra.simulate(proj, dists, n=3000, seed=42)
    r2 = sra.simulate(proj, dists, n=3000, seed=42)
    assert r1.percentiles == r2.percentiles
    assert r1.criticality == r2.criticality
    assert r1.mean_finish_days == r2.mean_finish_days


def test_gaussian_copula_recovers_target_correlation():
    target = np.array([[1.0, 0.6, 0.2], [0.6, 1.0, 0.4], [0.2, 0.4, 1.0]])
    samples = sra.gaussian_copula(target, n=80_000, seed=1)  # (n, 3) standard-normal margins
    emp = np.corrcoef(samples, rowvar=False)
    assert np.max(np.abs(emp - target)) < 0.02


def test_monte_carlo_error_shrinks_with_sqrt_n():
    # Across fixed seeds the spread of the mean-finish estimate shrinks ~1/sqrt(N).
    proj, a = build_network([("A", 5), ("B", 5), ("C", 5)],
                            [("A", "B", RT.FS, 0), ("B", "C", RT.FS, 0)])
    dists = {c.id: sra.Triangular(3, 5, 10) for c in proj.activities}

    def spread(n):
        means = [sra.simulate(proj, dists, n=n, seed=s).mean_finish_days for s in range(8)]
        return float(np.std(means))

    s_small = spread(1_000)
    s_large = spread(4_000)
    assert s_large < 0.75 * s_small  # 4x iterations -> ~1/2 the error


@pytest.mark.parametrize(
    "dist, lo, hi",
    [
        (sra.Triangular(2, 5, 9), 2, 9),
        (sra.BetaPert(2, 5, 9), 2, 9),
        (sra.Empirical((2, 4, 6, 8)), 2, 8),
    ],
)
def test_bounded_sampler_stays_in_support(dist, lo, hi):
    proj, a = build_network([("A", 5)], [])  # single activity: finish offset == sampled duration
    res = sra.simulate(proj, {a["A"].id: dist}, n=5_000, seed=2)
    assert (res.percentiles[10] - EPOCH).days >= lo - 1
    assert (res.percentiles[90] - EPOCH).days <= hi + 1
    assert res.percentiles[10] <= res.percentiles[50] <= res.percentiles[90]


def test_lognormal_sampler_is_positive_and_monotone():
    proj, a = build_network([("A", 5)], [])
    res = sra.simulate(proj, {a["A"].id: sra.Lognormal(mean=1.6, sigma=0.3)}, n=5_000, seed=4)
    assert (res.percentiles[10] - EPOCH).days >= 1
    assert res.percentiles[10] <= res.percentiles[50] <= res.percentiles[90]
