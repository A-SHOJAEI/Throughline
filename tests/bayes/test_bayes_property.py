"""Property invariants for the NIG update (Hypothesis): precision grows, the mean estimate tightens
with consistent data, sequential updating equals batch (conjugacy), and the posterior-predictive
integrates to 1. RED until scheduling_platform.bayes is implemented.
"""
from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from scheduling_platform import bayes

pytestmark = pytest.mark.property

priors = st.builds(
    bayes.NIG,
    mu=st.floats(min_value=-3, max_value=3),
    kappa=st.floats(min_value=0.5, max_value=5),
    alpha=st.floats(min_value=2.5, max_value=6),
    beta=st.floats(min_value=0.5, max_value=4),
)


def _var_mu(p):
    return p.beta / (p.kappa * (p.alpha - 1.0))


@settings(max_examples=60, deadline=None)
@given(priors, st.lists(st.floats(min_value=-5, max_value=5), min_size=1, max_size=20))
def test_precision_increases_with_data(prior, obs):
    post = bayes.update(prior, obs)
    assert post.kappa >= prior.kappa
    assert post.alpha >= prior.alpha


@settings(max_examples=60, deadline=None)
@given(priors, st.integers(min_value=1, max_value=30))
def test_mean_variance_shrinks_after_observing(prior, n):
    post = bayes.update(prior, [prior.mu] * n)  # data exactly at the prior mean
    assert _var_mu(post) <= _var_mu(prior) + 1e-12


@settings(max_examples=60, deadline=None)
@given(priors, st.integers(min_value=1, max_value=15), st.integers(min_value=1, max_value=15))
def test_more_data_gives_a_tighter_mean(prior, n1, extra):
    fewer = bayes.update(prior, [prior.mu] * n1)
    more = bayes.update(prior, [prior.mu] * (n1 + extra))
    assert _var_mu(more) <= _var_mu(fewer) + 1e-12


@settings(max_examples=60, deadline=None)
@given(priors, st.lists(st.floats(min_value=-4, max_value=4), min_size=2, max_size=12))
def test_sequential_equals_batch(prior, obs):
    mid = len(obs) // 2
    seq = bayes.update(bayes.update(prior, obs[:mid]), obs[mid:])
    batch = bayes.update(prior, obs)
    assert seq.mu == pytest.approx(batch.mu, abs=1e-9)
    assert seq.kappa == pytest.approx(batch.kappa, abs=1e-9)
    assert seq.alpha == pytest.approx(batch.alpha, abs=1e-9)
    assert seq.beta == pytest.approx(batch.beta, abs=1e-9)


def test_posterior_predictive_integrates_to_one():
    pred = bayes.predictive(bayes.NIG(mu=2.2, kappa=7.0, alpha=5.5, beta=1.6))
    xs = np.linspace(pred.loc - 40 * pred.scale, pred.loc + 40 * pred.scale, 20_001)
    assert abs(float(np.trapezoid(pred.pdf(xs), xs)) - 1.0) < 1e-3


def test_predictive_sampler_matches_its_moments():
    pred = bayes.predictive(bayes.NIG(mu=2.2, kappa=7.0, alpha=5.5, beta=1.6))
    rng = np.random.Generator(np.random.PCG64(0))
    s = pred.sample(rng, 200_000)
    assert abs(float(s.mean()) - pred.mean) < 0.02
    assert abs(float(s.var()) - pred.variance) / pred.variance < 0.1


def test_empty_observations_returns_the_prior():
    prior = bayes.NIG(mu=2.0, kappa=2.0, alpha=3.0, beta=1.5)
    post = bayes.update(prior, [])
    assert (post.mu, post.kappa, post.alpha, post.beta) == (2.0, 2.0, 3.0, 1.5)
    assert post.provenance["n_observations"] == 0
