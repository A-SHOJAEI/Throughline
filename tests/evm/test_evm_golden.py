"""Golden / oracle: a hand-worked example computed by Walt Lipke's published Earned Schedule
formulas (docs/specs/evm-earned-schedule.md) — ES via linear PV-curve interpolation, SV(t)=ES-AT,
SPI(t)=ES/AT, IEAC(t)=PD/SPI(t) — plus the classic EVM metrics. The trust anchor for the metric set.

RED until scheduling_platform.evm is implemented.
"""
from __future__ import annotations

import pytest

from scheduling_platform import evm

# Cumulative planned value by period (S-curve), BAC = 1000, planned duration PD = 8.
PV = [50.0, 150.0, 300.0, 500.0, 700.0, 850.0, 950.0, 1000.0]

pytestmark = pytest.mark.golden


def test_classic_evm_metrics_at_period_5():
    r = evm.evm(PV, ev=600.0, ac=650.0, period=5)
    assert r.pv == pytest.approx(700.0)   # PV at end of period 5
    assert r.bac == pytest.approx(1000.0)
    assert r.sv == pytest.approx(-100.0)  # EV - PV
    assert r.cv == pytest.approx(-50.0)   # EV - AC
    assert r.spi == pytest.approx(600.0 / 700.0)
    assert r.cpi == pytest.approx(600.0 / 650.0)
    assert r.tcpi == pytest.approx(400.0 / 350.0)        # (BAC-EV)/(BAC-AC)
    assert r.eac == pytest.approx(1000.0 * 650.0 / 600.0)  # BAC / CPI
    assert r.etc == pytest.approx(r.eac - 650.0)


def test_earned_schedule_interpolates_between_pv_periods():
    r = evm.earned_schedule(PV, ev_now=600.0, at=5)
    # EV 600 lands between PV(4)=500 and PV(5)=700 -> ES = 4 + (600-500)/(700-500) = 4.5
    assert r.es == pytest.approx(4.5)
    assert r.sv_t == pytest.approx(-0.5)        # ES - AT
    assert r.spi_t == pytest.approx(0.9)        # ES / AT
    assert r.pd == 8
    assert r.ieac_t == pytest.approx(8.0 / 0.9)  # PD / SPI(t)


def test_earned_schedule_on_a_pv_breakpoint_and_completion():
    assert evm.earned_schedule(PV, ev_now=500.0, at=4).es == pytest.approx(4.0)  # exactly on PV(4)
    assert evm.earned_schedule(PV, ev_now=1000.0, at=9).es == pytest.approx(8.0)  # complete -> ES = PD
    # below the first period's PV: interpolate from the origin
    assert evm.earned_schedule(PV, ev_now=25.0, at=1).es == pytest.approx(0.5)
