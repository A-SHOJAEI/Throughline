"""Golden / oracle: the closed-form Normal-Inverse-Gamma posterior equals a slow numerical
integrator within tolerance, and the posterior-predictive is the expected Student-t
(docs/specs/bayesian-update.md). numpy-only grid integration is the independent oracle (no scipy).

RED until scheduling_platform.bayes is implemented.
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from scheduling_platform import bayes

pytestmark = pytest.mark.golden


def _numerical_posterior(prior, obs):
    """Posterior NIG params by integrating prior x likelihood on a (mu, sigma^2) grid."""
    mu = np.linspace(prior.mu - 6.0, prior.mu + 6.0, 500)
    s2 = np.linspace(1e-3, 10.0, 500)
    grid_mu, grid_s2 = np.meshgrid(mu, s2, indexing="ij")

    # log NIG prior = log Normal(mu | mu0, s2/kappa0) + log InvGamma(s2 | alpha0, beta0)
    log_prior = (
        -0.5 * np.log(2 * np.pi * grid_s2 / prior.kappa)
        - prior.kappa * (grid_mu - prior.mu) ** 2 / (2 * grid_s2)
        + prior.alpha * math.log(prior.beta) - math.lgamma(prior.alpha)
        - (prior.alpha + 1) * np.log(grid_s2) - prior.beta / grid_s2
    )
    log_lik = np.zeros_like(grid_mu)
    for xi in obs:
        log_lik += -0.5 * np.log(2 * np.pi * grid_s2) - (xi - grid_mu) ** 2 / (2 * grid_s2)

    w = np.exp(log_prior + log_lik - (log_prior + log_lik).max())
    w /= w.sum()
    e_mu = float((w * grid_mu).sum())
    e_s2 = float((w * grid_s2).sum())
    var_mu = float((w * grid_mu**2).sum()) - e_mu**2
    var_s2 = float((w * grid_s2**2).sum()) - e_s2**2
    alpha = 2.0 + e_s2**2 / var_s2          # InvGamma moment matching
    return e_mu, e_s2 / var_mu, alpha, e_s2 * (alpha - 1.0)  # mu, kappa, alpha, beta


def test_closed_form_update_matches_numerical_integrator():
    prior = bayes.NIG(mu=2.0, kappa=2.0, alpha=3.0, beta=1.5)
    obs = [2.5, 2.3, 2.1, 2.4, 2.2]  # mean 2.3 != prior mean -> exercises the cross term
    post = bayes.update(prior, obs)
    n_mu, n_kappa, n_alpha, n_beta = _numerical_posterior(prior, obs)

    assert abs(post.mu - n_mu) < 0.02
    assert abs(post.kappa - n_kappa) / n_kappa < 0.06
    assert abs(post.alpha - n_alpha) / n_alpha < 0.06
    assert abs(post.beta - n_beta) / n_beta < 0.06


def test_closed_form_hand_values():
    # n=5, xbar=2.3, ss=0.10 -> kappa'=7, mu'=15.5/7, alpha'=5.5, beta'=1.5+0.05+0.9/14
    prior = bayes.NIG(mu=2.0, kappa=2.0, alpha=3.0, beta=1.5)
    post = bayes.update(prior, [2.5, 2.3, 2.1, 2.4, 2.2])
    assert post.kappa == pytest.approx(7.0)
    assert post.mu == pytest.approx(15.5 / 7)
    assert post.alpha == pytest.approx(5.5)
    assert post.beta == pytest.approx(1.5 + 0.05 + 0.9 / 14)


def test_predictive_is_student_t_with_expected_parameters():
    post = bayes.NIG(mu=2.214, kappa=7.0, alpha=5.5, beta=1.614)
    pred = bayes.predictive(post)
    assert pred.df == pytest.approx(2 * post.alpha)
    assert pred.loc == pytest.approx(post.mu)
    expected_scale = math.sqrt(post.beta * (post.kappa + 1) / (post.alpha * post.kappa))
    assert pred.scale == pytest.approx(expected_scale)
