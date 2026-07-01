"""Benchmark: a heavy POST job endpoint returns its handle immediately (the work is async), and a CRUD
read is within an interactive budget. Gated under coverage. RED until scheduling_platform.api exists.
"""
from __future__ import annotations

import time

import pytest

from _api import make_authed

pytestmark = pytest.mark.benchmark

BUDGET_S = 1.0


def _under_coverage() -> bool:
    try:
        import coverage

        return coverage.Coverage.current() is not None
    except Exception:
        return False


def test_forecast_job_post_returns_handle_immediately():
    client, ids, h = make_authed()
    t0 = time.perf_counter()
    r = client.post(f"/projects/{ids['project']}/forecasts", headers=h, json={"iterations": 10000})
    elapsed = time.perf_counter() - t0
    assert r.status_code == 202
    if not _under_coverage():
        assert elapsed < BUDGET_S, f"job POST took {elapsed:.2f}s (budget {BUDGET_S:.0f}s)"


def test_crud_read_is_within_budget():
    client, ids, h = make_authed()
    t0 = time.perf_counter()
    r = client.get(f"/projects/{ids['project']}", headers=h)
    elapsed = time.perf_counter() - t0
    assert r.status_code == 200
    if not _under_coverage():
        assert elapsed < BUDGET_S
