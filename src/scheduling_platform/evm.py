# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""EVM + Earned Schedule (Roadmap Phase 2, §7.3).

Classic Earned Value Management plus Walt Lipke's Earned Schedule, which fixes EVM's fatal flaw
(cost-based schedule variance collapses to zero at completion even on a late project). ES is the
time t* at which the planned-value curve reaches the current earned value, by linear interpolation.
Pure, deterministic functions over a cumulative PV curve; provenance on every result (ADR 0001/0006).
numpy-only (and only for the benchmark's curve building — the math is plain Python).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EvmResult:
    pv: float
    ev: float
    ac: float
    bac: float
    sv: float
    cv: float
    spi: float
    cpi: float
    tcpi: float
    eac: float
    etc: float
    provenance: dict


@dataclass(frozen=True)
class EsResult:
    es: float
    sv_t: float
    spi_t: float
    ieac_t: float
    pd: int
    at: float
    provenance: dict


def _safe_div(num, den):
    return num / den if den else float("inf")


def evm(pv_curve, ev, ac, period) -> EvmResult:
    """Classic EVM at `period` (1-based). PV beyond planned completion clamps to BAC (flat curve)."""
    pd = len(pv_curve)
    bac = float(pv_curve[-1])
    if period < 1:
        pv = 0.0
    elif period <= pd:
        pv = float(pv_curve[period - 1])
    else:
        pv = bac

    sv = ev - pv
    cv = ev - ac
    spi = _safe_div(ev, pv)
    cpi = _safe_div(ev, ac)
    tcpi = _safe_div(bac - ev, bac - ac)
    eac = _safe_div(bac, cpi)  # BAC / CPI
    etc = eac - ac
    provenance = {
        "engine": "scheduling_platform.evm",
        "formula": "EVM (PMI): SV=EV-PV, CV=EV-AC, SPI=EV/PV, CPI=EV/AC, EAC=BAC/CPI, TCPI=(BAC-EV)/(BAC-AC)",
        "status_period": period,
        "bac": bac,
    }
    return EvmResult(pv, float(ev), float(ac), bac, sv, cv, spi, cpi, tcpi, eac, etc, provenance)


def earned_schedule(pv_curve, ev_now, at) -> EsResult:
    """Earned Schedule (Lipke): ES = t* where cumulative PV(t*) = ev_now, by linear interpolation."""
    pd = len(pv_curve)
    bac = float(pv_curve[-1])

    if ev_now >= bac:
        es = float(pd)
    elif ev_now <= 0:
        es = 0.0
    else:
        c = 0  # number of whole periods earned (cumulative PV <= ev_now)
        for i, pv in enumerate(pv_curve):
            if pv <= ev_now:
                c = i + 1
            else:
                break
        pv_c = float(pv_curve[c - 1]) if c >= 1 else 0.0
        pv_next = float(pv_curve[c]) if c < pd else bac
        es = c + (ev_now - pv_c) / (pv_next - pv_c)

    sv_t = es - at
    spi_t = _safe_div(es, at)
    ieac_t = _safe_div(pd, spi_t)  # PD / SPI(t)
    provenance = {
        "engine": "scheduling_platform.evm",
        "method": "Earned Schedule (Lipke): ES via PV-curve interpolation, SV(t)=ES-AT, SPI(t)=ES/AT, IEAC(t)=PD/SPI(t)",
        "at": at,
        "pd": pd,
        "bac": bac,
    }
    return EsResult(es, sv_t, spi_t, ieac_t, pd, float(at), provenance)
