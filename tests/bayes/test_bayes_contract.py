"""Contract: updated parameters carry provenance (which observations, when, source) and the update
is deterministic (ADR 0001 / 0006 / 0008). RED until scheduling_platform.bayes is implemented.
"""
from __future__ import annotations

import pytest

from scheduling_platform import bayes

pytestmark = pytest.mark.contract


def test_posterior_carries_provenance():
    prior = bayes.NIG(mu=2.0, kappa=2.0, alpha=3.0, beta=1.5)
    post = bayes.update(prior, [2.1, 2.0, 2.2], source="crew-A productivity", observed_at="2026-05-31")
    prov = post.provenance
    assert prov.get("n_observations") == 3
    assert prov.get("source") == "crew-A productivity"
    assert prov.get("observed_at") == "2026-05-31"
    assert prov.get("method")


def test_update_is_deterministic():
    prior = bayes.NIG(mu=2.0, kappa=2.0, alpha=3.0, beta=1.5)
    obs = [2.1, 1.9, 2.2, 2.0]
    a = bayes.update(prior, obs, source="s", observed_at="2026-05-31")
    b = bayes.update(prior, obs, source="s", observed_at="2026-05-31")
    assert (a.mu, a.kappa, a.alpha, a.beta) == (b.mu, b.kappa, b.alpha, b.beta)
    assert a.provenance == b.provenance  # provenance is wall-clock-free (uses the passed-in stamp)
