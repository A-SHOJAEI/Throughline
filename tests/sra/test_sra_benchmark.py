"""Benchmark: 10k iterations x 5k-activity network < 30 s (docs/specs/monte-carlo-sra.md).

Wall-clock assertion gated under coverage (the tracer ~2x's runtime), same convention as the CPM
and DCMA benchmarks. RED until scheduling_platform.sra is implemented.
"""
from __future__ import annotations

import time

import pytest

from _sra import RT, build_network
from scheduling_platform import sra

pytestmark = pytest.mark.benchmark

N_ITER = 10_000
N_ACT = 5_000
BUDGET_S = 30.0


def _under_coverage() -> bool:
    try:
        import coverage

        return coverage.Coverage.current() is not None
    except Exception:
        return False


def test_10k_iterations_5k_activities_under_budget():
    acts = [(f"A{i}", 1) for i in range(N_ACT)]
    edges = [(f"A{i}", f"A{i + 1}", RT.FS, 0) for i in range(N_ACT - 1)]
    proj, _ = build_network(acts, edges)
    dists = {x.id: sra.Triangular(1, 3, 6) for x in proj.activities}

    t0 = time.perf_counter()
    sra.simulate(proj, dists, n=N_ITER, seed=0)
    elapsed = time.perf_counter() - t0
    if not _under_coverage():
        assert elapsed < BUDGET_S, f"SRA took {elapsed:.1f}s (budget {BUDGET_S:.0f}s)"
