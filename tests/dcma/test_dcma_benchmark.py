"""Benchmark: full 14-point assessment < 500 ms @ 10k activities, after CPM is computed
(docs/specs/dcma14-validator.md §"Performance budget"). RED until scheduling_platform.dcma.

The wall-clock assertion is gated under coverage: the trace function ~2x's runtime and would make
a timing budget meaningless (same convention as the CPM benchmark).
"""
from __future__ import annotations

import time

import pytest

from _dcma import clean_chain
from scheduling_platform import dcma

pytestmark = pytest.mark.benchmark

N = 10_000
ASSESS_BUDGET_S = 0.500


def _under_coverage() -> bool:
    try:
        import coverage

        return coverage.Coverage.current() is not None
    except Exception:
        return False


def test_assess_10k_under_budget():
    proj, _ = clean_chain(n=N, dur=1)
    t0 = time.perf_counter()
    dcma.assess(proj)
    elapsed = time.perf_counter() - t0
    if not _under_coverage():
        assert elapsed < ASSESS_BUDGET_S, f"assess took {elapsed * 1000:.0f}ms (budget 500ms)"
