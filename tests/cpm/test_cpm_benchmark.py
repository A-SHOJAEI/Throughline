"""Benchmark: full CPM recompute < 200 ms @ 10k activities; near-critical scan < 100 ms
(docs/specs/cpm-kernel.md). RED until scheduling_platform.cpm is implemented.
"""
from __future__ import annotations

import time

import pytest

from _cpm import build_network
from scheduling_platform import cpm
from scheduling_platform.models import RelationshipType as RT

pytestmark = pytest.mark.benchmark

N = 10_000
RECOMPUTE_BUDGET_S = 0.200
NEAR_CRITICAL_BUDGET_S = 0.100


def _under_coverage() -> bool:
    try:
        import coverage

        return coverage.Coverage.current() is not None
    except Exception:
        return False


def _chain():
    activities = [(f"A{i}", 1) for i in range(N)]
    edges = [(f"A{i}", f"A{i + 1}", RT.FS, 0) for i in range(N - 1)]
    return build_network(activities, edges)


def test_recompute_10k_under_budget():
    proj, _ = _chain()
    t0 = time.perf_counter()
    cpm.compute(proj)
    elapsed = time.perf_counter() - t0
    if not _under_coverage():
        assert elapsed < RECOMPUTE_BUDGET_S, f"recompute took {elapsed * 1000:.0f}ms (budget 200ms)"


def test_near_critical_scan_10k_under_budget():
    proj, _ = _chain()
    t0 = time.perf_counter()
    cpm.near_critical(proj, 5)
    elapsed = time.perf_counter() - t0
    if not _under_coverage():
        assert elapsed < NEAR_CRITICAL_BUDGET_S, (
            f"near-critical scan took {elapsed * 1000:.0f}ms (budget 100ms)"
        )
