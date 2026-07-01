# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Smoke + contract test for the end-to-end reality-capture loop demo (scripts/demo_capture_loop.py).

Asserts the showcase actually exercises the loop AND that the ADR invariants hold on the produced snapshot:
a model-detected defect on reported-complete work becomes a HUMAN-GATED rework proposal; an approved rework
moves the forecast LATER (never earlier) without touching the baseline; the variance narrative passes the
faithfulness gate; and the snapshot artifacts are written. Requires the `capture` extra (open3d)."""
from __future__ import annotations

import json
import pathlib
import sys

import pytest

pytest.importorskip("open3d", reason="capture extra (open3d) not installed")

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
import demo_capture_loop  # noqa: E402

pytestmark = pytest.mark.golden


def test_capture_loop_demo_runs_and_holds_invariants(tmp_path):
    snap = demo_capture_loop.run_demo(tmp_path)

    # scan → detect → %C: zone 4 reads 60% (3 of its 5 columns installed); the crack is on a zone-3 column
    assert snap["zone4_pct_from_scan"] == pytest.approx(0.6)
    z3 = snap["detections"]["COL-Z3"]
    assert z3["defect_class"] == "crack" and z3["state"] == "installed-but-defective"

    # defect → human-gated rework (ADR 0013): exactly one proposal, queued for review, then approved
    assert snap["rework"]["proposed_and_queued"] == 1
    assert snap["rework"]["approved"] == 1
    assert snap["rework"]["proposals"][0]["model"] == "capture2d-defect-s2ds-v1"

    # approved rework re-times the forecast LATER (never earlier) and stays forecast-only
    rf = snap["reforecast"]
    assert rf["p80_after_rework_wd"] >= rf["p80_before_wd"]
    assert rf["rework_slip_wd"] >= 0 and rf["forecast_only"] is True

    # narrative passes the ADR-0005 faithfulness gate; invariants hold
    assert snap["narrative"]["validation_ok"] is True
    assert snap["narrative"]["status"] == "awaiting_approval"
    assert snap["invariants"] == {"baseline_untouched": True, "rework_always_human_gated": True,
                                  "llm_authored_schedule": False}

    # snapshot artifacts written
    for fname in ("capture_loop_snapshot.json", "REWORK_REGISTER.md", "VARIANCE_NARRATIVE.md"):
        assert (tmp_path / fname).exists(), f"missing demo artifact {fname}"
    reloaded = json.loads((tmp_path / "capture_loop_snapshot.json").read_text())
    assert reloaded["project"] == snap["project"]
