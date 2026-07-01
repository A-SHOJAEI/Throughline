# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Bayesian duration updating — Normal-Inverse-Gamma conjugate update in log-space (Phase 2, §7.3).

Updates an activity-class duration prior from observed (log-)productivity in closed form (no MCMC at
runtime, ADR 0006), and exposes the Student-t posterior-predictive that the Monte Carlo component
consumes. Pure functions with deterministic, wall-clock-free provenance (ADR 0001). numpy-only.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True)
class NIG:
    """Normal-Inverse-Gamma parameters on (log-)duration: mean mu, pseudo-count kappa, IG(alpha, beta)."""

    mu: float
    kappa: float
    alpha: float
    beta: float
    provenance: dict = field(default_factory=dict)


@dataclass(frozen=True)
class StudentT:
    """Student-t (the NIG posterior-predictive): a sampler + density the SRA can consume."""

    df: float
    loc: float
    scale: float

    def pdf(self, x):
        x = np.asarray(x, dtype=float)
        nu = self.df
        z = (x - self.loc) / self.scale
        log_c = (
            math.lgamma((nu + 1) / 2.0) - math.lgamma(nu / 2.0)
            - 0.5 * math.log(nu * math.pi) - math.log(self.scale)
        )
        return np.exp(log_c) * (1.0 + z * z / nu) ** (-(nu + 1) / 2.0)

    def sample(self, rng, n):
        return self.loc + self.scale * rng.standard_t(self.df, n)

    @property
    def mean(self):
        return self.loc if self.df > 1 else math.nan

    @property
    def variance(self):
        return self.scale**2 * self.df / (self.df - 2.0) if self.df > 2 else math.inf


def update(prior: NIG, observations, *, source=None, observed_at=None) -> NIG:
    """Closed-form NIG posterior after observing `observations` (Roadmap §7.3)."""
    x = np.asarray(list(observations), dtype=float)
    n = int(x.size)
    provenance = {
        "method": "NIG conjugate update (log-space)",
        "n_observations": n,
        "source": source,
        "observed_at": observed_at,
    }
    if n == 0:
        return NIG(prior.mu, prior.kappa, prior.alpha, prior.beta, provenance)

    xbar = float(x.mean())
    kappa_ = prior.kappa + n
    mu_ = (prior.kappa * prior.mu + n * xbar) / kappa_
    alpha_ = prior.alpha + n / 2.0
    ss = float(((x - xbar) ** 2).sum())
    beta_ = prior.beta + 0.5 * ss + (prior.kappa * n * (xbar - prior.mu) ** 2) / (2.0 * kappa_)
    return NIG(mu_, kappa_, alpha_, beta_, provenance)


def predictive(posterior: NIG) -> StudentT:
    """Posterior-predictive Student-t: df = 2 alpha, loc = mu, scale^2 = beta (kappa+1)/(alpha kappa)."""
    df = 2.0 * posterior.alpha
    scale = math.sqrt(posterior.beta * (posterior.kappa + 1.0) / (posterior.alpha * posterior.kappa))
    return StudentT(df, posterior.mu, scale)
