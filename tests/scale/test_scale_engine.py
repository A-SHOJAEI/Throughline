"""D4 — scale: the engine hot paths (CPM recompute, near-critical scan) hold at 50k-100k activities within
a wall-clock + memory budget with near-linear scaling. Real numbers on this host; skipped under the coverage
tracer (it ~2x's runtime). The HTTP 50-100k concurrent-load run is on the deploy lane (loadtest/)."""
from __future__ import annotations

import pathlib
import sys
import time
import tracemalloc

import pytest

sys.path.insert(0, "tests/cpm")
from _cpm import build_network  # noqa: E402  (shared CPM network builder)

from scheduling_platform import cpm  # noqa: E402
from scheduling_platform.models import RelationshipType as RT  # noqa: E402

pytestmark = pytest.mark.benchmark
ROOT = pathlib.Path(__file__).resolve().parents[2]

# budgets carry headroom over the measured baseline (50k compute 2.16s / 100k 4.77s / near_crit 2.83s / 104MB)
BUDGET = {50_000: 5.0, 100_000: 10.0}
NEAR_CRITICAL_100K_S = 7.0
PEAK_MEM_100K_MB = 400.0
MAX_SCALING_RATIO = 3.0          # 100k/50k compute ratio — catches a superlinear regression (measured ~2.2)


def _under_coverage() -> bool:
    try:
        import coverage
        return coverage.Coverage.current() is not None
    except Exception:
        return False


def _chain(n):
    acts = [(f"A{i}", 1) for i in range(n)]
    edges = [(f"A{i}", f"A{i + 1}", RT.FS, 0) for i in range(n - 1)]
    return build_network(acts, edges)[0]


def _time(fn):
    t0 = time.perf_counter()
    fn()
    return time.perf_counter() - t0


def test_cpm_compute_scales_to_100k_within_budget():
    if _under_coverage():
        pytest.skip("budgets disabled under the coverage tracer")
    times = {}
    for n in (50_000, 100_000):
        proj = _chain(n)
        times[n] = _time(lambda: cpm.compute(proj))
        assert times[n] < BUDGET[n], f"compute@{n} took {times[n]:.2f}s (budget {BUDGET[n]}s)"
    ratio = times[100_000] / times[50_000]
    assert ratio < MAX_SCALING_RATIO, f"scaling ratio {ratio:.1f} (want < {MAX_SCALING_RATIO}, ~linear)"


def test_planned_value_curve_is_not_quadratic():
    """Regression (load test found /metrics at ~23s @ 1k): the PV-curve must be ~O(N+T), not O(T*N) with a
    per-cell calendar walk. At 10k a chain it must finish well under a second."""
    if _under_coverage():
        pytest.skip("budgets disabled under the coverage tracer")
    from scheduling_platform import api
    proj = _chain(10_000)
    assert _time(lambda: api._planned_value_curve(proj)) < 2.0


def test_near_critical_and_memory_at_100k():
    if _under_coverage():
        pytest.skip("budgets disabled under the coverage tracer")
    proj = _chain(100_000)
    cpm.compute(proj)
    assert _time(lambda: cpm.near_critical(proj, 5)) < NEAR_CRITICAL_100K_S
    tracemalloc.start()
    cpm.compute(proj)
    peak = tracemalloc.get_traced_memory()[1] / 1e6
    tracemalloc.stop()
    assert peak < PEAK_MEM_100K_MB, f"peak {peak:.0f}MB (budget {PEAK_MEM_100K_MB}MB)"


# --------------------------------------------------------------------------- load harness (deploy lane)
def test_locustfile_defines_a_load_user():
    lf = ROOT / "loadtest" / "locustfile.py"
    assert lf.exists(), "loadtest/locustfile.py must exist"
    text = lf.read_text(encoding="utf-8")
    assert "HttpUser" in text and "@task" in text and "Authorization" in text
    # locust itself is a deploy-lane dependency (not installed in the base/CI env) — file contract only here


def test_k6_script_hits_the_api():
    k6 = ROOT / "loadtest" / "k6-smoke.js"
    assert k6.exists(), "loadtest/k6-smoke.js must exist"
    assert "http" in k6.read_text(encoding="utf-8").lower()


def test_scale_report_records_engine_numbers_and_deploy_plan():
    rep = ROOT / "docs" / "reports" / "scale-load.md"
    assert rep.exists(), "docs/reports/scale-load.md must exist"
    text = rep.read_text(encoding="utf-8").lower()
    assert "100k" in text or "100,000" in text or "100000" in text
    assert "locust" in text and ("p95" in text or "latency" in text)
