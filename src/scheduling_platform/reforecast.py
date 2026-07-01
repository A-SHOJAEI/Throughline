# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Continuous re-forecast orchestrator (Phase 4 part 2, §6.5.4) → Milestone M5.

Closes the loop: accepted progress → updated %C + remaining durations → Bayesian posterior on the
activity-class duration (bayes.py) → recompute CPM + probabilistic forecast (sra.py, incremental) →
publish P50/P80 + driver attribution → on a threshold breach, alert + auto-draft a narrative through
the M3 validator + HITL. So the forecast stays anchored to what's actually being built — explainably,
and **forecast-only**: the contractual baseline is never auto-rebaselined (ADR 0001). Re-baseline is a
separate, governed, multi-approval event. numpy/engine-only; deterministic given a seed.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

from . import bayes, narrative, sra

_EPS = 1e-6


class ReBaselineRequiresApproval(Exception):
    """Re-baselining is a governed multi-approval event — never an automatic side effect (ADR 0001)."""


@dataclass(frozen=True)
class ReforecastResult:
    percentiles: dict            # {p10,p50,p80,p90: working-day offset from the data date}
    p50: float
    p80: float
    deterministic_finish: float
    drivers: list
    changed_activities: list
    provenance: dict
    posterior: object            # the updated NIG
    resampled: bool              # False == cache hit (no posterior moved)
    forecast_durations: dict = field(default_factory=dict, repr=False)


def remaining_duration(baseline_dur: float, pct: float, spi_t: float = 1.0) -> float:
    """RD_a = (1 − %C_a) · BaselineDuration_a / SPI(t)_a — monotonically decreasing in %C."""
    spi = spi_t if spi_t else 1.0
    return max(0.0, 1.0 - pct) * baseline_dur / spi


def _forecast_durations(project, actuals, posterior_mu) -> dict:
    out = {}
    for a in project.activities:
        rec = actuals.get(a.source_code) or {}
        pct = float(rec.get("pct", 0.0) or 0.0)
        if pct >= 1.0 and rec.get("actual") is not None:
            out[a.source_code] = float(rec["actual"])           # completed → known actual
        else:
            out[a.source_code] = float(posterior_mu)            # remaining work → posterior expectation
    return out


def _changed(prev_durs, new_durs, eps=_EPS) -> list:
    if prev_durs is None:
        return sorted(new_durs)
    return sorted(c for c, d in new_durs.items()
                  if c not in prev_durs or abs(d - prev_durs[c]) > eps)


def reforecast(project, actuals, *, prior, n: int = 300, seed: int = 0, prev=None, eps=_EPS) -> ReforecastResult:
    """One re-forecast pass over the accepted actuals. `actuals` maps activity source_code →
    {"pct": float, "actual": float|None}. Incremental: if no posterior moved vs `prev`, returns the
    cached result without resampling."""
    completed = [float(r["actual"]) for r in actuals.values()
                 if (r.get("pct", 0) or 0) >= 1.0 and r.get("actual") is not None]
    posterior = bayes.update(prior, completed, source="reforecast")
    durs = _forecast_durations(project, actuals, posterior.mu)
    changed = _changed(prev.forecast_durations if prev is not None else None, durs, eps)

    if prev is not None and not changed:
        return replace(prev, resampled=False, changed_activities=[])

    dists, det_dists = {}, {}
    for a in project.activities:
        d = durs[a.source_code]
        rec = actuals.get(a.source_code) or {}
        if (rec.get("pct", 0) or 0) >= 1.0:
            dists[a.id] = sra.Triangular(d, d, d)               # known → point mass, no uncertainty
        else:
            dists[a.id] = sra.Triangular(0.9 * d, d, 1.25 * d)  # remaining work carries uncertainty
        det_dists[a.id] = sra.Triangular(d, d, d)

    res = sra.simulate(project, dists, n=n, seed=seed)
    det = sra.simulate(project, det_dists, n=2, seed=seed)
    dd = project.data_date
    code_of = {a.id: a.source_code for a in project.activities}
    pct = {f"p{q}": float((res.percentiles[q] - dd).days) for q in (10, 50, 80, 90)}
    drivers = [{"id": code_of[d.activity_id], "criticality": d.criticality, "score": d.score}
               for d in res.drivers[:5]]
    provenance = {
        "engine": "scheduling_platform.reforecast",
        "forecast_only": True,
        "observations": sorted(actuals.keys()),
        "posterior_mu": posterior.mu,
        "method": "bayes(NIG) → cpm → incremental Monte Carlo (sra)",
    }
    return ReforecastResult(
        percentiles=pct, p50=pct["p50"], p80=pct["p80"],
        deterministic_finish=float((det.percentiles[50] - dd).days),
        drivers=drivers, changed_activities=changed, provenance=provenance,
        posterior=posterior, resampled=True, forecast_durations=durs,
    )


def rebaseline(project, *, approvals, required: int = 2) -> dict:
    """The governed exception to forecast-only: re-baselining requires N DISTINCT approvals (ADR 0001).
    Distinctness is counted here (defense-in-depth) so a duplicate-laden list cannot satisfy the
    threshold even if a caller does not pre-dedupe."""
    distinct = list(dict.fromkeys(approvals))            # de-dupe, order-preserving
    if len(distinct) < required:
        raise ReBaselineRequiresApproval(
            f"re-baseline is a governed event needing {required} distinct approvals; got {len(distinct)}")
    return {"approvals": distinct, "governed": True, "project_id": str(project.id)}


def deviation_issues(result: ReforecastResult, *, baseline_finish_offset: float, threshold_wd: float = 5) -> list:
    """Emit a BCF-style Issue when the P80 finish slips beyond threshold against the baseline."""
    slip = result.percentiles["p80"] - baseline_finish_offset
    if slip < threshold_wd:
        return []
    return [{"kind": "schedule-deviation", "slip_wd": round(slip),
             "p80_finish_wd": result.percentiles["p80"], "threshold_wd": threshold_wd}]


def auto_narrative(project, result: ReforecastResult, *, baseline_finish_offset: float, evidence, llm,
                   method: str = "AACE RP 29R-03 MIP 3.7"):
    """Auto-draft the variance narrative for a slip — routed through the M3 faithfulness validator +
    HITL (narrative.generate). It is never auto-finalized; numbers come from this forecast."""
    slip = round(result.percentiles["p80"] - baseline_finish_offset)
    scenario = {
        "question": "Why did the forecast finish move?",
        "method": method,
        "facts": {"p80_slip_wd": slip},
        "required_sections": ("summary", "cause", "evidence"),
    }
    return narrative.generate(scenario, llm=llm, evidence=evidence)
