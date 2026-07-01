"""Contract: deterministic; provenance on every metric set (source curve, status, formula id).
RED until scheduling_platform.evm is implemented.
"""
from __future__ import annotations

import pytest

from scheduling_platform import evm

pytestmark = pytest.mark.contract

PV = [100.0, 200.0, 300.0, 400.0]


def test_metrics_carry_provenance():
    r = evm.evm(PV, ev=150.0, ac=160.0, period=2)
    assert r.provenance.get("engine")
    assert r.provenance.get("status_period") == 2
    assert r.provenance.get("bac") == pytest.approx(400.0)
    s = evm.earned_schedule(PV, ev_now=150.0, at=2)
    assert s.provenance.get("engine")
    assert s.provenance.get("method")
    assert s.provenance.get("at") == 2


def test_evm_and_es_are_deterministic():
    a = evm.evm(PV, ev=150.0, ac=160.0, period=2)
    b = evm.evm(PV, ev=150.0, ac=160.0, period=2)
    assert (a.sv, a.cv, a.spi, a.cpi, a.eac, a.etc, a.tcpi) == (b.sv, b.cv, b.spi, b.cpi, b.eac, b.etc, b.tcpi)
    assert a.provenance == b.provenance
    s1 = evm.earned_schedule(PV, ev_now=150.0, at=2)
    s2 = evm.earned_schedule(PV, ev_now=150.0, at=2)
    assert (s1.es, s1.sv_t, s1.spi_t, s1.ieac_t) == (s2.es, s2.sv_t, s2.spi_t, s2.ieac_t)
