# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Monte Carlo Schedule Risk Analysis + driver attribution (Roadmap Phase 2, §7.3).

A probabilistic completion forecast (P10/P50/P80/P90) by Monte Carlo over the constraint-aware CPM
network, with per-activity criticality and explainable driver attribution. Requires the Phase-1.5
constraint-aware kernel (`cpm.py`); criticality uses its `critical = TF <= 0` rule.

Performance comes from running ALL iterations together in integer working-day-offset space: on a
single shared calendar the kernel's working-time arithmetic is plain integer addition, so the
forward/backward pass is a handful of numpy ops per node over N-length int32 arrays (ADR 0002).
The per-iteration arithmetic is transcribed from `cpm._solve` so the result matches `cpm.compute`
exactly for any duration vector (the golden test enumerates with `cpm` as the oracle).

numpy-only (scipy is not a dependency). Reads the network into numpy arrays; never mutates the ORM.
"""
from __future__ import annotations

from dataclasses import dataclass
from collections import deque

import numpy as np

from . import cpm
from .errors import ScheduleCycleError

_INT = np.int32
# Constraints whose date refers to the START (snap forward); the rest refer to the FINISH (snap back).
_START_CONSTRAINTS = {"SNET", "MSO", "SNLT"}


# --------------------------------------------------------------------------- duration distributions


@dataclass(frozen=True)
class Triangular:
    low: float
    mode: float
    high: float

    def _sample(self, rng, n):
        if self.high <= self.low:  # degenerate point mass (numpy rejects left == right)
            return np.full(n, self.low, dtype=float)
        return rng.triangular(self.low, self.mode, self.high, n)

    def ppf(self, u):
        u = np.clip(np.asarray(u, dtype=float), 0.0, 1.0)
        lo, m, hi = self.low, self.mode, self.high
        if hi <= lo:
            return np.full_like(u, lo)
        fc = (m - lo) / (hi - lo)  # CDF at the mode
        left = lo + np.sqrt(u * (hi - lo) * (m - lo))
        right = hi - np.sqrt((1.0 - u) * (hi - lo) * (hi - m))
        return np.where(u <= fc, left, right)


@dataclass(frozen=True)
class BetaPert:
    low: float
    mode: float
    high: float
    lamb: float = 4.0

    def _sample(self, rng, n):
        lo, m, hi = self.low, self.mode, self.high
        if hi <= lo:
            return np.full(n, lo, dtype=float)
        a = 1.0 + self.lamb * (m - lo) / (hi - lo)
        b = 1.0 + self.lamb * (hi - m) / (hi - lo)
        return lo + rng.beta(a, b, n) * (hi - lo)

    def ppf(self, u):  # inverse incomplete-beta has no numpy-only closed form
        raise NotImplementedError("correlated beta-PERT sampling needs an inverse-beta (scipy); use Lognormal/Triangular/Empirical")


@dataclass(frozen=True)
class Lognormal:
    mean: float  # mean of the underlying normal (log space)
    sigma: float

    def _sample(self, rng, n):
        return rng.lognormal(self.mean, self.sigma, n)

    def ppf(self, u):
        return np.exp(self.mean + self.sigma * _probit(u))


@dataclass(frozen=True)
class Empirical:
    values: tuple
    weights: tuple | None = None

    def _sample(self, rng, n):
        vals = np.asarray(self.values, dtype=float)
        p = None
        if self.weights is not None:
            w = np.asarray(self.weights, dtype=float)
            p = w / w.sum()
        return rng.choice(vals, size=n, p=p)

    def ppf(self, u):
        u = np.asarray(u, dtype=float)
        vals = np.asarray(self.values, dtype=float)
        order = np.argsort(vals)
        sv = vals[order]
        if self.weights is None:
            idx = np.clip(np.ceil(u * len(sv)).astype(int) - 1, 0, len(sv) - 1)
            return sv[idx]
        cw = np.cumsum(np.asarray(self.weights, dtype=float)[order])
        cw = cw / cw[-1]
        return sv[np.clip(np.searchsorted(cw, u, side="left"), 0, len(sv) - 1)]


@dataclass(frozen=True)
class Driver:
    activity_id: object
    criticality: float
    sensitivity: float
    score: float


@dataclass(frozen=True)
class SraResult:
    percentiles: dict        # {10/50/80/90 -> date}
    criticality: dict        # {activity_id -> float in [0,1]}
    drivers: list            # [Driver, ...] sorted by score desc
    mean_finish_days: float
    provenance: dict
    iterations: int
    seed: int


# --------------------------------------------------------------------------- correlation helper


def gaussian_copula(corr, n, seed) -> np.ndarray:
    """`n` samples of latent standard normals with the given correlation matrix (shape (n, k)).

    `corrcoef(samples, rowvar=False)` recovers `corr` within Monte-Carlo error. Used to correlate
    duration sampling (Φ then per-marginal inverse-CDF); exposed and tested on its own.
    """
    sigma = np.asarray(corr, dtype=float)
    sigma = 0.5 * (sigma + sigma.T)  # symmetrize
    try:
        chol = np.linalg.cholesky(sigma)
    except np.linalg.LinAlgError:  # not positive-definite -> clip to the nearest PSD matrix
        vals, vecs = np.linalg.eigh(sigma)
        vals = np.clip(vals, 1e-12, None)
        sigma = vecs @ np.diag(vals) @ vecs.T
        d = np.sqrt(np.diag(sigma))
        sigma = sigma / np.outer(d, d)
        chol = np.linalg.cholesky(sigma)
    rng = np.random.Generator(np.random.PCG64(seed))
    z = rng.standard_normal(size=(sigma.shape[0], n))
    return (chol @ z).T


# Acklam's rational approximation of the inverse standard-normal CDF (probit), |error| < 1.2e-9.
# No-dependency (numpy-only); lets the copula map correlated normals through a marginal inverse-CDF.
_A = (-3.969683028665376e1, 2.209460984245205e2, -2.759285104469687e2,
      1.383577518672690e2, -3.066479806614716e1, 2.506628277459239e0)
_B = (-5.447609879822406e1, 1.615858368580409e2, -1.556989798598866e2,
      6.680131188771972e1, -1.328068155288572e1)
_C = (-7.784894002430293e-3, -3.223964580411365e-1, -2.400758277161838e0,
      -2.549732539343734e0, 4.374664141464968e0, 2.938163982698783e0)
_D = (7.784695709041462e-3, 3.224671290700398e-1, 2.445134137142996e0, 3.754408661907416e0)


def _probit(p):
    p = np.clip(np.asarray(p, dtype=float), 1e-15, 1 - 1e-15)
    lo, hi = p < 0.02425, p > 1 - 0.02425
    mid = ~(lo | hi)
    out = np.empty_like(p)
    q = np.sqrt(-2.0 * np.log(np.where(lo, p, 0.5)))
    out = np.where(lo, (((((_C[0] * q + _C[1]) * q + _C[2]) * q + _C[3]) * q + _C[4]) * q + _C[5])
                   / ((((_D[0] * q + _D[1]) * q + _D[2]) * q + _D[3]) * q + 1.0), out)
    q = np.sqrt(-2.0 * np.log(np.where(hi, 1.0 - p, 0.5)))
    out = np.where(hi, -(((((_C[0] * q + _C[1]) * q + _C[2]) * q + _C[3]) * q + _C[4]) * q + _C[5])
                   / ((((_D[0] * q + _D[1]) * q + _D[2]) * q + _D[3]) * q + 1.0), out)
    q = np.where(mid, p, 0.5) - 0.5
    r = q * q
    out = np.where(mid, (((((_A[0] * r + _A[1]) * r + _A[2]) * r + _A[3]) * r + _A[4]) * r + _A[5]) * q
                   / (((((_B[0] * r + _B[1]) * r + _B[2]) * r + _B[3]) * r + _B[4]) * r + 1.0), out)
    return out


def _norm_cdf(z):
    """Standard-normal CDF (Zelen & Severo rational approximation, |error| < 7.5e-8)."""
    z = np.asarray(z, dtype=float)
    t = 1.0 / (1.0 + 0.2316419 * np.abs(z))
    d = 0.3989422804014327 * np.exp(-z * z / 2.0)
    poly = t * (0.319381530 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))))
    return np.where(z >= 0, 1.0 - d * poly, d * poly)


def correlated_sample(dists, correlation, *, n, seed) -> np.ndarray:
    """(n, k) correlated samples: Gaussian copula -> normal CDF -> each marginal's inverse-CDF (ppf)."""
    u = _norm_cdf(gaussian_copula(correlation, n, seed))
    return np.column_stack([dists[j].ppf(u[:, j]) for j in range(len(dists))])


# --------------------------------------------------------------------------- simulator


def _materialize(project):
    """(ids, index, dur_authored, single-cal spec, topo order, preds, succs, constraint offsets)."""
    activities = project.activities
    v = len(activities)
    ids = [a.id for a in activities]
    index = {a.id: i for i, a in enumerate(activities)}
    specs = [cpm._cal_spec(a.calendar) for a in activities]
    if any(s != specs[0] for s in specs):
        raise NotImplementedError(
            "multi-calendar Monte Carlo is not yet supported; all activities must share one calendar"
        )
    mask, exc = specs[0] if specs else cpm._cal_spec(None)

    preds = [[] for _ in range(v)]
    succs = [[] for _ in range(v)]
    indeg = [0] * v
    for r in project.relationships:
        pi = index[r.predecessor.id]
        si = index[r.successor.id]
        rec = (pi, si, r.type.value, r.lag_days or 0)
        preds[si].append(rec)
        succs[pi].append(rec)
        indeg[si] += 1

    queue = deque(i for i in range(v) if indeg[i] == 0)
    order = []
    deg = list(indeg)
    while queue:
        u = queue.popleft()
        order.append(u)
        for (_pi, si, _t, _lag) in succs[u]:
            deg[si] -= 1
            if deg[si] == 0:
                queue.append(si)
    if len(order) != v:
        raise ScheduleCycleError("activity network contains a cycle")

    data_date = project.data_date
    con = []
    for a in activities:
        c = cpm._constraint(a)  # (type, date) or None
        if c is None:
            con.append(None)
        else:
            ctype, cdate = c
            # Snap the constraint date to a working day exactly as the kernel does (start
            # constraints forward, finish constraints back), THEN take its working-day offset --
            # otherwise a date on a non-working day lands one working day off from cpm.
            if ctype in _START_CONSTRAINTS:
                snapped = cpm._next_working(mask, exc, cdate)
            else:
                snapped = cpm._prev_working(mask, exc, cdate)
            con.append((ctype, cpm._signed_working_days_between(mask, exc, data_date, snapped)))

    dur_authored = [a.duration_days or 0 for a in activities]
    return ids, dur_authored, (mask, exc), order, preds, succs, con


def _fin_pin(coff, d):
    """Forward ES offset that lands the reported finish on offset `coff` (d==0 milestone -> coff)."""
    return np.where(d >= 1, coff - d + 1, coff)


def _fin_inst(coff, d):
    """Backward LF-instant offset pinning the reported finish to offset `coff`."""
    return np.where(d >= 1, coff + 1, coff)


def simulate(project, dists, *, n=10_000, seed=0, correlation=None) -> SraResult:
    ids, dur_authored, (mask, exc), order, preds, succs, con = _materialize(project)
    v = len(ids)
    data_date = project.data_date
    # Sample each activity's duration as an int32 N-vector (no dense float64 V x N matrix).
    # A (V x V, activity-order) correlation matrix routes sampling through the Gaussian copula
    # (correlated normals -> normal CDF -> each marginal's inverse-CDF); otherwise margins are independent.
    rng = np.random.Generator(np.random.PCG64(seed))
    cu = _norm_cdf(gaussian_copula(correlation, n, seed)) if correlation is not None else None
    dur = [None] * v
    for i in range(v):
        dist = dists.get(ids[i])
        if dist is None:
            dur[i] = np.full(n, dur_authored[i], dtype=_INT)
        elif cu is not None:
            dur[i] = np.clip(np.rint(dist.ppf(cu[:, i])), 0, None).astype(_INT)
        else:
            dur[i] = np.clip(np.rint(dist._sample(rng, n)), 0, None).astype(_INT)

    zero = np.zeros(n, dtype=_INT)

    # Forward pass (topo order) in working-day-offset space; ES/EF are EF instants (ES + dur).
    es = [None] * v
    ef = [None] * v
    for i in order:
        best = zero.copy()  # data-date floor = offset 0
        di = dur[i]
        for (pi, _si, t, lag) in preds[i]:
            if t == "FS":
                cand = ef[pi] + lag
            elif t == "SS":
                cand = es[pi] + lag
            elif t == "FF":
                cand = ef[pi] + lag - di
            elif t == "SF":
                cand = es[pi] + lag - di
            else:
                cand = best
            best = np.maximum(best, cand)
        c = con[i]
        if c is not None:
            ctype, coff = c
            if ctype == "MSO":
                best = np.full(n, coff, dtype=_INT)
            elif ctype == "MFO":
                best = _fin_pin(coff, di).astype(_INT)
            elif ctype == "SNET":
                best = np.maximum(best, coff)
            elif ctype == "FNET":
                best = np.maximum(best, _fin_pin(coff, di).astype(_INT))
            # SNLT / FNLT: no forward effect
        es[i] = best
        ef[i] = best + di

    finish = zero.copy()
    for i in range(v):
        finish = np.maximum(finish, ef[i])
    deadline = finish
    del ef  # only needed for the forward candidates + the project finish

    # Backward pass (reverse topo); accumulate criticality (TF <= 0) and free per-node arrays.
    lf = [None] * v
    crit_count = np.zeros(v, dtype=np.int64)
    for i in reversed(order):
        di = dur[i]
        best = deadline.copy()
        for (_pi, si, t, lag) in succs[i]:
            ls_k = lf[si] - dur[si]
            if t == "FS":
                cand = ls_k - lag
            elif t == "SS":
                cand = (ls_k - lag) + di
            elif t == "FF":
                cand = lf[si] - lag
            elif t == "SF":
                cand = (lf[si] - lag) + di
            else:
                cand = ls_k - lag
            best = np.minimum(best, cand)
        c = con[i]
        if c is not None:
            ctype, coff = c
            if ctype == "MSO":
                best = coff + di
            elif ctype == "MFO":
                best = _fin_inst(coff, di).astype(_INT)
            elif ctype == "SNLT":
                best = np.minimum(best, coff + di)
            elif ctype == "FNLT":
                best = np.minimum(best, _fin_inst(coff, di).astype(_INT))
            # SNET / FNET: no backward effect
        lf[i] = best
        tf = (best - di) - es[i]  # LS - ES, signed
        crit_count[i] = int(np.count_nonzero(tf <= 0))
        es[i] = None  # free as consumed

    criticality = {ids[i]: crit_count[i] / n for i in range(v)}

    # Percentiles: discrete inverse-empirical-CDF (smallest finish offset with cumulative >= p).
    finish_sorted = np.sort(finish)

    def _pct(p):
        idx = int(np.ceil(p * n)) - 1
        idx = min(n - 1, max(0, idx))
        return cpm._add_working_days(mask, exc, data_date, int(finish_sorted[idx]))

    percentiles = {q: _pct(q / 100.0) for q in (10, 50, 80, 90)}
    mean_finish_days = float(finish.mean())

    # Driver attribution: criticality x |corr(duration, finish)| (cruciality).
    finish_f = finish.astype(float)
    drivers = []
    finish_varies = finish_f.std() > 0
    for i in range(v):
        di = dur[i]
        if not finish_varies or di.std() == 0:
            sensitivity = 0.0
        else:
            c = np.corrcoef(di.astype(float), finish_f)[0, 1]
            sensitivity = 0.0 if np.isnan(c) else abs(float(c))
        ci = criticality[ids[i]]
        drivers.append(Driver(ids[i], ci, sensitivity, ci * sensitivity))
    drivers.sort(key=lambda d: d.score, reverse=True)

    provenance = {
        "engine": "scheduling_platform.sra",
        "version": "1",
        "method": "monte-carlo forward-backward (vectorized, single-calendar offset space)",
        "iterations": n,
        "seed": seed,
        "activity_count": v,
    }
    return SraResult(percentiles, criticality, drivers, mean_finish_days, provenance, n, seed)
