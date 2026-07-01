# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Defect → human-gated rework (ADR 0013).

A defect-segmentation model flags an installed element as defective; `capture.detect` turns that into an
`INSTALLED_DEFECTIVE` Detection with an earned-credit multiplier `quality ∈ [0,1)`. This module turns such a
detection into a **ReworkProposal** — append-only, provenance-bearing evidence — and gates ALL of its schedule
effect behind explicit human approval.

The rules this module enforces (ADR 0013):
  * A proposal is NEVER auto-applied, regardless of model confidence — rework is a scope/quality judgement
    with cost + contractual consequences, so it always needs a human (proposed → approved | rejected).
  * An *approved* proposal affects the RE-FORECAST only: it discounts the affected activity's forecast %C to
    `pct × quality` (the lost-credit fraction `1 − quality` is the work to redo), re-using the existing
    remaining-work machinery in `reforecast`. It never mutates the approved baseline (ADR 0001) and never
    overwrites the stored observed %C — the discount is applied in a read-only adjusted view.
  * The severity → rework_fraction mapping is deterministic; the LLM may draft the rationale but never the
    numeric impact (ADR 0005). Every proposal carries full provenance (ADR 0007).

Pure-Python + offline (mirrors the progress evidence/review pattern); references activities by value.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from .capture_states import INSTALLED_DEFECTIVE  # dependency-light (no open3d) — keeps the forecast lane clean

# Proposal lifecycle (always human-gated — there is no auto-apply state).
PROPOSED = "proposed"
APPROVED = "approved"
REJECTED = "rejected"


class InvalidReworkTransition(Exception):
    """Raised on an illegal review transition (approving/rejecting an already-decided proposal)."""


@dataclass
class ReworkProposal:
    """A reviewable proposal that some of an activity's completed work must be redone because of a detected
    defect. Evidence, not authoring: it references the activity by value (`activity_code`) and carries its own
    provenance so "why is there rework here?" is answerable from the single row (ADR 0007)."""
    id: str
    project_id: object
    activity_code: str
    bim_guid: str
    defect_class: str
    severity: float           # compromised fraction = 1 − quality
    quality: float            # surviving earned-credit multiplier ∈ [0,1)
    rework_fraction: float    # fraction of the activity's work to redo = 1 − quality (deterministic)
    confidence: float         # the detection's confidence
    provenance_uri: str       # the capture frame/file pointer
    model_version: str        # the defect model that flagged it
    status_ts: object = None
    rationale: str = ""       # human/LLM-drafted explanation — never the authoritative numeric impact
    review_state: str = PROPOSED
    proposed_by: object = None
    reviewed_by: object = None


@dataclass
class ReworkStore:
    proposals: dict = field(default_factory=dict)


def propose_from_detection(detection, *, activity_code: str, project_id, provenance_uri: str,
                           model_version: str, status_ts=None, rationale: str = "",
                           proposed_by=None) -> ReworkProposal | None:
    """Build a (still un-submitted) rework proposal from a defective detection, or return ``None`` when the
    detection is not actionable rework (not `INSTALLED_DEFECTIVE`, no defect class, or full quality). The
    rework fraction is `1 − quality`, computed deterministically — never inferred by an LLM."""
    if detection.state != INSTALLED_DEFECTIVE or not getattr(detection, "defect_class", None):
        return None
    quality = max(0.0, min(1.0, float(detection.quality)))
    if quality >= 1.0:
        return None                                    # nominally defective but no credit lost → no rework
    frac = round(1.0 - quality, 6)
    return ReworkProposal(
        id=str(uuid.uuid4()), project_id=project_id, activity_code=activity_code,
        bim_guid=detection.bim_guid, defect_class=detection.defect_class,
        severity=frac, quality=round(quality, 6), rework_fraction=frac,
        confidence=float(detection.confidence), provenance_uri=provenance_uri,
        model_version=model_version, status_ts=status_ts, rationale=rationale,
        review_state=PROPOSED, proposed_by=proposed_by)


def submit(store: ReworkStore, proposal: ReworkProposal | None) -> ReworkProposal | None:
    """Register a proposal in the store (still `PROPOSED` — awaiting human review). A ``None`` (no actionable
    rework) is passed through unchanged."""
    if proposal is None:
        return None
    store.proposals[proposal.id] = proposal
    return proposal


def approve(store: ReworkStore, proposal_id: str, *, approver: str) -> ReworkProposal:
    """Human approval — the ONLY path by which a rework proposal gains any forecast effect (ADR 0013)."""
    p = store.proposals[proposal_id]
    if p.review_state != PROPOSED:
        raise InvalidReworkTransition(f"cannot approve a rework proposal in state '{p.review_state}'")
    p.review_state = APPROVED
    p.reviewed_by = approver
    return p


def reject(store: ReworkStore, proposal_id: str, *, approver: str) -> ReworkProposal:
    p = store.proposals[proposal_id]
    if p.review_state != PROPOSED:
        raise InvalidReworkTransition(f"cannot reject a rework proposal in state '{p.review_state}'")
    p.review_state = REJECTED
    p.reviewed_by = approver
    return p


def rework_queue(store: ReworkStore, project_id) -> list:
    """Proposals awaiting human review for the project."""
    return [p for p in store.proposals.values()
            if p.project_id == project_id and p.review_state == PROPOSED]


def approved_rework(store: ReworkStore, project_id) -> list:
    return [p for p in store.proposals.values()
            if p.project_id == project_id and p.review_state == APPROVED]


def rework_adjusted_actuals(actuals: dict, store: ReworkStore, project_id) -> dict:
    """Return a NEW actuals map (`{code: {"pct", "actual"}}`) for `reforecast`, with each activity carrying an
    APPROVED rework discounted to `pct × quality` (worst quality wins if several apply). A discounted activity
    drops below complete, so its `actual` is cleared and the remaining work is re-timed by the forecaster.
    Pure: the input map and rows are not mutated — the observed %C and the baseline are preserved (ADR 0001).
    Only APPROVED proposals take effect; `PROPOSED`/`REJECTED` are ignored."""
    worst_quality: dict = {}
    for p in approved_rework(store, project_id):
        prev = worst_quality.get(p.activity_code)
        if prev is None or p.quality < prev:
            worst_quality[p.activity_code] = p.quality

    adjusted: dict = {}
    for code, rec in actuals.items():
        row = dict(rec)                                    # copy — never mutate the caller's evidence
        q = worst_quality.get(code)
        if q is not None:
            row["pct"] = round(float(rec.get("pct", 0.0) or 0.0) * q, 6)
            if row["pct"] < 1.0:
                row["actual"] = None                       # re-opened → remaining work re-timed by posterior
        adjusted[code] = row
    return adjusted
