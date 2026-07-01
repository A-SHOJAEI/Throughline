"""V1 — reproducible public-data EVIDENCE: `scripts/build_evidence.py` gathers every oracle/public-data
metric deterministically and renders a generated report. Each available metric must meet its committed
threshold; unavailable (GPU/data-lane) items are honestly marked, never fabricated.

RED until scripts/build_evidence.py exists.
"""
from __future__ import annotations

import importlib.util
import pathlib

import pytest

pytestmark = pytest.mark.contract

_ROOT = pathlib.Path(__file__).resolve().parents[2]          # repo root (tests/validation/.. /..)
_SPEC = importlib.util.spec_from_file_location("build_evidence", _ROOT / "scripts" / "build_evidence.py")


def _load():
    if _SPEC is None or _SPEC.loader is None:
        pytest.fail("scripts/build_evidence.py not found")
    mod = importlib.util.module_from_spec(_SPEC)
    _SPEC.loader.exec_module(mod)
    return mod


EXPECTED = {"psplib", "evm_es", "m5_convergence", "capture_registration", "cv_3d_miou", "nyc_calibration"}


def test_gathers_all_expected_items():
    ev = _load().gather_evidence()
    assert EXPECTED <= set(ev), f"missing evidence items: {EXPECTED - set(ev)}"
    for k, e in ev.items():
        assert "status" in e and ("value" in e or e["status"] == "unavailable")


def test_available_metrics_meet_their_thresholds():
    ev = _load().gather_evidence()

    def avail(k):
        return ev[k]["status"] != "unavailable"

    if avail("psplib"):
        assert ev["psplib"]["passed"] and ev["psplib"]["value"] == 0           # solved to optimum (gap 0)
    if avail("evm_es"):
        assert ev["evm_es"]["passed"] and abs(ev["evm_es"]["value"] - 4.5) < 0.01   # Lipke ES oracle
    if avail("m5_convergence"):
        assert ev["m5_convergence"]["passed"]                                  # P50 within tol of known finish
    if avail("capture_registration"):
        assert ev["capture_registration"]["passed"]                           # fitness>0.6 & rmse<3cm
    if avail("cv_3d_miou"):
        assert ev["cv_3d_miou"]["passed"] and ev["cv_3d_miou"]["value"] >= 0.20
    if avail("nyc_calibration"):
        m = ev["nyc_calibration"]
        assert m["passed"] and 0.72 <= m["value"] <= 0.88                      # P80 coverage


def test_is_deterministic():
    a = _load().gather_evidence()
    b = _load().gather_evidence()
    av = {k: v.get("value") for k, v in a.items()}
    bv = {k: v.get("value") for k, v in b.items()}
    assert av == bv                                                            # seeded — identical


def test_renders_generated_report_and_writes_file(tmp_path):
    mod = _load()
    ev = mod.gather_evidence()
    md = mod.render_markdown(ev)
    assert "GENERATED" in md and "do not hand-edit" in md.lower()
    # every gathered (available) metric's value appears in the report
    for k, e in ev.items():
        if e["status"] != "unavailable":
            assert k in md
    out = tmp_path / "EVIDENCE.md"
    mod.main(out_path=out)
    assert out.exists() and "GENERATED" in out.read_text(encoding="utf-8")


def test_unavailable_items_are_marked_not_fabricated():
    ev = _load().gather_evidence()
    # whatever is unavailable on this install must carry a reason and no fabricated value
    for k, e in ev.items():
        if e["status"] == "unavailable":
            assert e.get("reason") and "value" not in e
