"""Property invariants for EVM + Earned Schedule (Hypothesis + the headline ES advantage).

RED until scheduling_platform.evm is implemented.
"""
from __future__ import annotations

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from scheduling_platform import evm

pytestmark = pytest.mark.property


@st.composite
def pv_curves(draw):
    n = draw(st.integers(min_value=3, max_value=12))
    increments = draw(st.lists(st.floats(min_value=1.0, max_value=20.0), min_size=n, max_size=n))
    return [float(x) for x in np.cumsum(increments)]


@settings(max_examples=60, deadline=None)
@given(pv_curves(), st.floats(min_value=0.02, max_value=0.98))
def test_es_is_bounded_by_planned_duration(pv, frac):
    r = evm.earned_schedule(pv, ev_now=frac * pv[-1], at=len(pv))
    assert 0.0 <= r.es <= len(pv)


@settings(max_examples=60, deadline=None)
@given(pv_curves(), st.floats(0.02, 0.7), st.floats(0.0, 0.25))
def test_es_increases_with_earned_value(pv, frac, bump):
    bac = pv[-1]
    e1 = evm.earned_schedule(pv, ev_now=frac * bac, at=len(pv)).es
    e2 = evm.earned_schedule(pv, ev_now=min(bac, (frac + bump) * bac), at=len(pv)).es
    assert e2 >= e1 - 1e-9


@settings(max_examples=60, deadline=None)
@given(pv_curves(), st.floats(0.02, 0.98), st.integers(1, 20))
def test_spi_t_identity_and_sign(pv, frac, at):
    r = evm.earned_schedule(pv, ev_now=frac * pv[-1], at=at)
    assert r.spi_t == pytest.approx(r.es / at)
    assert (r.es <= at) == (r.spi_t <= 1.0)  # ES <= AT  <=>  SPI(t) <= 1


def test_late_completion_cost_metrics_hide_lateness_that_es_reveals():
    # The ES advantage: a project finishes all work (EV=BAC) two periods late.
    pv = [100.0, 200.0, 300.0, 400.0, 500.0]  # PD=5, BAC=500
    r = evm.evm(pv, ev=500.0, ac=520.0, period=7)        # period 7 > PD -> PV clamps to BAC
    s = evm.earned_schedule(pv, ev_now=500.0, at=7)
    assert r.sv == pytest.approx(0.0)    # cost schedule variance says "on schedule"
    assert r.spi == pytest.approx(1.0)   # cost SPI says "on schedule"
    assert s.es == pytest.approx(5.0)    # ES caps at PD
    assert s.sv_t == pytest.approx(-2.0)  # ES shows two periods late
    assert s.spi_t < 1.0
