"""Golden / oracle: a tiny network whose completion distribution is computable by exhaustive
enumeration (two parallel activities with discrete duration outcomes). The Monte Carlo simulator,
sampling the same discrete distributions, must recover the enumerated P50/P80 and per-activity
criticality. Criticality uses the kernel's `critical = TF <= 0` rule (Phase 1.5).

RED until scheduling_platform.sra is implemented.
"""
from __future__ import annotations

import pytest

from _sra import RT, build_network
from scheduling_platform import cpm, sra

pytestmark = pytest.mark.golden


def _pmf_quantile(pmf, p):
    """Smallest value whose cumulative probability reaches p (inverse empirical CDF)."""
    cum = 0.0
    for v in sorted(pmf):
        cum += pmf[v]
        if cum >= p - 1e-9:
            return v
    return max(pmf)


def test_two_parallel_activities_match_exact_enumeration():
    # A and B run in parallel (no relationships); project finish = max(EF_A, EF_B).
    # A's duration is 2, 4 or 6 (equally likely); B is fixed at 5.
    proj, a = build_network([("A", 4), ("B", 5)], [])
    a_values = (2, 4, 6)

    # Exact enumeration using the deterministic kernel as the per-scenario oracle.
    pmf = {}
    crit = {a["A"].id: 0.0, a["B"].id: 0.0}
    for av in a_values:
        a["A"].duration_days = av
        a["B"].duration_days = 5
        result = cpm.compute(proj)
        prob = 1.0 / len(a_values)
        pmf[result.project_finish] = pmf.get(result.project_finish, 0.0) + prob
        for aid in crit:
            if aid in result.critical:
                crit[aid] += prob

    exact_p50 = _pmf_quantile(pmf, 0.50)
    exact_p80 = _pmf_quantile(pmf, 0.80)

    dists = {a["A"].id: sra.Empirical((2, 4, 6)), a["B"].id: sra.Empirical((5,))}
    res = sra.simulate(proj, dists, n=40_000, seed=7)

    assert res.percentiles[50] == exact_p50
    assert res.percentiles[80] == exact_p80
    assert abs(res.criticality[a["A"].id] - crit[a["A"].id]) <= 0.03  # exact 1/3
    assert abs(res.criticality[a["B"].id] - crit[a["B"].id]) <= 0.03  # exact 2/3


def test_series_chain_sums_durations():
    # A(3) -> B(4) FS, both fixed: finish is deterministic at data_date + 7 working days.
    proj, a = build_network([("A", 3), ("B", 4)], [("A", "B", RT.FS, 0)])
    dists = {a["A"].id: sra.Empirical((3,)), a["B"].id: sra.Empirical((4,))}
    res = sra.simulate(proj, dists, n=2_000, seed=1)
    expected = cpm.compute(proj).project_finish
    assert res.percentiles[10] == expected == res.percentiles[90]  # no variance -> single point
    assert res.criticality[a["A"].id] == 1.0  # the only path is always critical
    assert res.criticality[a["B"].id] == 1.0
