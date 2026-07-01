"""Phase-2.5 closeout: correlated duration sampling via the Gaussian copula (M2 carry-forward).

A no-dependency inverse-normal CDF (probit) lets simulate map the tested gaussian_copula's correlated
normals through each activity's marginal inverse-CDF. RED until sra gains _probit + correlation wiring.
"""
from __future__ import annotations

import numpy as np
import pytest

from _sra import RT, build_network
from scheduling_platform import sra


def _spearman(x, y):
    rx = np.argsort(np.argsort(x))
    ry = np.argsort(np.argsort(y))
    return float(np.corrcoef(rx, ry)[0, 1])


@pytest.mark.golden
def test_probit_matches_known_z_quantiles():
    p = np.array([0.5, 0.975, 0.025, 0.8413447460685429, 0.99])
    z = sra._probit(p)
    expected = np.array([0.0, 1.959963985, -1.959963985, 1.0, 2.326347874])
    assert np.max(np.abs(np.asarray(z) - expected)) < 1e-5


@pytest.mark.golden
def test_inverse_cdf_quantiles():
    tri = sra.Triangular(2, 5, 9)  # CDF at the mode = (5-2)/(9-2) = 3/7
    assert float(tri.ppf(0.0)) == pytest.approx(2.0)
    assert float(tri.ppf(3 / 7)) == pytest.approx(5.0)
    assert float(tri.ppf(1.0)) == pytest.approx(9.0)

    emp = sra.Empirical((1, 2, 3, 4))
    assert float(emp.ppf(0.25)) == 1.0
    assert float(emp.ppf(0.5)) == 2.0
    weighted = sra.Empirical((10, 20), weights=(0.1, 0.9))
    assert float(weighted.ppf(0.5)) == 20.0  # value 20 holds 90% of the mass

    with pytest.raises(NotImplementedError):
        sra.BetaPert(2, 5, 9).ppf(0.5)


@pytest.mark.property
def test_correlated_sampling_recovers_target_correlation():
    # Two lognormal margins correlated via the copula: the sampled durations' rank correlation tracks
    # the target (a Gaussian copula slightly attenuates rank corr by (6/pi)*arcsin(rho/2)).
    dists = [sra.Lognormal(mean=1.6, sigma=0.4), sra.Lognormal(mean=1.6, sigma=0.4)]
    rho = 0.8
    samples = sra.correlated_sample(dists, [[1.0, rho], [rho, 1.0]], n=60_000, seed=1)
    assert samples.shape == (60_000, 2)
    assert abs(_spearman(samples[:, 0], samples[:, 1]) - rho) < 0.06


@pytest.mark.property
def test_positive_correlation_widens_the_finish_tail():
    # Series A->B (finish = A + B): positive correlation inflates Var(A+B), widening the tail, while
    # leaving the mean essentially unchanged.
    proj, a = build_network([("A", 5), ("B", 5)], [("A", "B", RT.FS, 0)])
    dists = {a["A"].id: sra.Lognormal(1.6, 0.5), a["B"].id: sra.Lognormal(1.6, 0.5)}

    indep = sra.simulate(proj, dists, n=30_000, seed=2)
    corr = sra.simulate(proj, dists, n=30_000, seed=2, correlation=[[1.0, 0.9], [0.9, 1.0]])

    indep_spread = (indep.percentiles[90] - indep.percentiles[10]).days
    corr_spread = (corr.percentiles[90] - corr.percentiles[10]).days
    assert corr.percentiles[90] >= indep.percentiles[90]      # upper tail widens
    assert corr_spread > indep_spread                          # overall distribution widens
    assert abs(corr.mean_finish_days - indep.mean_finish_days) < 0.10 * indep.mean_finish_days
