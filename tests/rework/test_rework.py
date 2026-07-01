# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Defect → human-gated rework proposal (ADR 0013). A detected defect produces a ReworkProposal that is
NEVER auto-applied (regardless of confidence); only an explicit human approval lets it discount the
*forecast* %C. The approved rework never mutates the baseline or the stored observed %C. RED until
`scheduling_platform.rework` exists."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from scheduling_platform import capture_states, rework

pytestmark = pytest.mark.golden


def _defective(quality=0.4, defect_class="crack", confidence=0.92):
    # A duck-typed detection (no `capture` import → no open3d) — proves the forecast/rework lane is
    # dependency-light (ADR 0004). `propose_from_detection` only reads these attributes.
    return SimpleNamespace(bim_guid="W1", state=capture_states.INSTALLED_DEFECTIVE, coverage=0.95,
                           quality=quality, confidence=confidence, defect_class=defect_class, detected=True)


def test_defect_detection_proposes_rework_not_auto_applied():
    p = rework.propose_from_detection(_defective(quality=0.4), activity_code="A", project_id="proj",
                                      provenance_uri="capture://frame/1", model_version="capture2d-defect-s2ds-v1")
    assert p is not None
    assert p.review_state == rework.PROPOSED               # proposed, NOT applied
    assert p.rework_fraction == pytest.approx(0.6)         # 1 - quality (deterministic)
    assert p.defect_class == "crack" and p.activity_code == "A" and p.bim_guid == "W1"
    # a clean / non-defective detection yields NO proposal
    clean = SimpleNamespace(bim_guid="W2", state=capture_states.VERIFIED_ACCEPTABLE, quality=1.0,
                            confidence=1.0, defect_class=None, detected=True)
    assert rework.propose_from_detection(clean, activity_code="A", project_id="proj",
                                         provenance_uri="capture://frame/1", model_version="m") is None


def test_rework_always_requires_human_approval_even_at_high_confidence():
    store = rework.ReworkStore()
    # confidence 0.999 must STILL NOT auto-apply — rework is always human-gated (ADR 0013, the core rule)
    p = rework.submit(store, rework.propose_from_detection(
        _defective(quality=0.3, confidence=0.999), activity_code="A", project_id="proj",
        provenance_uri="capture://frame/1", model_version="m"))
    assert p.review_state == rework.PROPOSED
    assert rework.rework_queue(store, "proj") == [p]       # sitting in the human queue
    assert rework.approved_rework(store, "proj") == []     # nothing approved yet

    rework.approve(store, p.id, approver="pm@site")
    assert store.proposals[p.id].review_state == rework.APPROVED
    assert rework.approved_rework(store, "proj") == [store.proposals[p.id]]
    assert rework.rework_queue(store, "proj") == []
    # illegal transitions are refused (cannot approve/reject an already-decided proposal)
    with pytest.raises(rework.InvalidReworkTransition):
        rework.approve(store, p.id, approver="pm@site")
    with pytest.raises(rework.InvalidReworkTransition):
        rework.reject(store, p.id, approver="pm@site")


def test_reject_keeps_forecast_unchanged():
    store = rework.ReworkStore()
    p = rework.submit(store, rework.propose_from_detection(
        _defective(), activity_code="A", project_id="proj", provenance_uri="capture://f", model_version="m"))
    rework.reject(store, p.id, approver="pm@site")
    assert store.proposals[p.id].review_state == rework.REJECTED
    assert rework.approved_rework(store, "proj") == []


def test_rework_adjusted_actuals_discounts_only_approved_and_is_pure():
    store = rework.ReworkStore()
    actuals = {"A": {"pct": 1.0, "actual": 20.0}, "B": {"pct": 1.0, "actual": 12.0}, "C": {"pct": 0.5, "actual": None}}
    pa = rework.submit(store, rework.propose_from_detection(_defective(quality=0.4), activity_code="A",
                       project_id="proj", provenance_uri="capture://f", model_version="m"))
    pb = rework.submit(store, rework.propose_from_detection(_defective(quality=0.5), activity_code="B",
                       project_id="proj", provenance_uri="capture://f", model_version="m"))
    rework.approve(store, pa.id, approver="pm")            # A approved → discounts
    # B left PROPOSED → must NOT affect the forecast

    adj = rework.rework_adjusted_actuals(actuals, store, "proj")
    assert adj["A"]["pct"] == pytest.approx(0.4)           # 1.0 * quality(0.4); rework needed
    assert adj["A"]["actual"] is None                      # no longer "complete" → remaining work re-timed
    assert adj["B"] == {"pct": 1.0, "actual": 12.0}        # proposed-only rework has NO effect
    assert adj["C"] == {"pct": 0.5, "actual": None}        # untouched
    # purity: the input map and its rows are not mutated (baseline/observed evidence preserved)
    assert actuals["A"] == {"pct": 1.0, "actual": 20.0}
    assert adj is not actuals


def test_rework_report_surfaces_proposals_with_provenance():
    from scheduling_platform import reports
    store = rework.ReworkStore()
    pa = rework.submit(store, rework.propose_from_detection(
        _defective(quality=0.4, defect_class="crack"), activity_code="A", project_id="proj",
        provenance_uri="capture://f/1", model_version="capture2d-defect-s2ds-v1"))
    rework.submit(store, rework.propose_from_detection(
        _defective(quality=0.6, defect_class="spalling"), activity_code="B", project_id="proj",
        provenance_uri="capture://f/2", model_version="capture2d-defect-s2ds-v1"))
    rework.approve(store, pa.id, approver="pm")

    model = reports.build_rework_report(store, "proj")
    assert isinstance(model, reports.ReportModel)
    tables = [b for s in model.sections for b in s.blocks if isinstance(b, reports.Table)]
    assert tables, "rework report must contain a proposals table"
    rows = tables[0].rows
    assert len(rows) == 2                                  # one row per proposal
    flat = " ".join(_disp_cell(c) for r in rows for c in r)
    for token in ("A", "B", "crack", "spalling", "approved", "proposed", "capture2d-defect-s2ds-v1",
                  "capture://f/1"):
        assert token in flat, f"rework report row missing {token!r} (provenance/contract)"


def _disp_cell(c) -> str:
    return c if isinstance(c, str) else str(c)


def test_rework_proposal_carries_full_provenance():
    p = rework.propose_from_detection(_defective(quality=0.4, defect_class="spalling", confidence=0.88),
                                      activity_code="COL-03", project_id="proj",
                                      provenance_uri="capture://scan/2026-06-30/frame12",
                                      model_version="capture2d-defect-s2ds-v1", rationale="spalling on column face")
    for fld in ("bim_guid", "activity_code", "defect_class", "severity", "quality", "rework_fraction",
                "confidence", "provenance_uri", "model_version"):
        assert getattr(p, fld) is not None, f"provenance field {fld} missing (ADR 0007)"
    assert p.confidence == 0.88 and p.model_version == "capture2d-defect-s2ds-v1"
    assert p.provenance_uri == "capture://scan/2026-06-30/frame12"
    assert p.severity == pytest.approx(0.6)                # compromised fraction = 1 - quality


def test_forecast_lane_does_not_require_open3d():
    # ADR 0004: importing the forecast/rework lane must NOT pull in the geometric capture stack (open3d),
    # so the engine installs + runs without the opt-in `capture` extra. Checked in a clean subprocess.
    import subprocess
    import sys
    code = ("import sys; import scheduling_platform.rework, scheduling_platform.reforecast; "
            "assert 'open3d' not in sys.modules, sorted(m for m in sys.modules if 'open3d' in m); "
            "import scheduling_platform.capture_states as cs; print(cs.INSTALLED_DEFECTIVE)")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "installed-but-defective"


def test_capture_state_constants_single_source_of_truth():
    # capture re-exports the constants from capture_states; pin no-drift so the literals can't diverge.
    pytest.importorskip("open3d", reason="capture extra (open3d) not installed")
    from scheduling_platform import capture
    for name in ("NOT_DETECTED", "VISIBLE_INSTALLED", "VERIFIED_ACCEPTABLE", "INSTALLED_DEFECTIVE"):
        assert getattr(capture, name) == getattr(capture_states, name)
