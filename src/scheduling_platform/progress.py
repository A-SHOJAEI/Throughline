# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Progress ingestion — the shared substrate for reality capture (Phase 4) and real EVM (§progress).

Progress enters from two sources (manual actuals + capture-derived) through ONE confidence-scored,
provenance-bearing model with a human review gate (ADR 0005). Observations are evidence: they NEVER
overwrite an authoring entity or a baseline (ADR 0001) — they reference activities only by source_code
(by value, ADR 0007), accumulate into a separate evidence store, and the transformation that turns an
approved observation into an ActualEvent is recorded. Below-threshold-confidence observations queue for
human review and do not touch the schedule until approved.

In-memory + offline (mirrors the canonical ProgressObservation/ActualEvent entities); the SQLAlchemy
persistence is the production wiring.
"""
from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field

DEFAULT_THRESHOLD = 0.7


class InvalidReviewTransition(Exception):
    """Raised on an illegal review-state transition (e.g. approving an already-applied or rejected obs)."""


class PeriodError(Exception):
    """Raised on an illegal status-period lifecycle transition (B1): a second open period, a
    non-advancing status date, entering actuals with no open period, or mutating a closed period."""


@dataclass
class StatusPeriod:
    """A status-update cycle (B1): a project's data date as-of `status_date`, opened for actuals entry
    and then CLOSED — immutable + audited thereafter (ADR 0001/0006)."""
    id: str
    project_id: object
    status_date: object
    state: str = "open"           # "open" | "closed"
    sequence: int = 0
    opened_by: object = None
    closed_by: object = None
    closed_at: object = None


@dataclass
class Observation:
    id: str
    project_id: object
    status_ts: object
    source_system: str
    confidence: float
    provenance_uri: str
    candidate_activity: list
    est_pct: object = None
    measured_qty: object = None
    location: object = None
    implicated_guid: object = None
    correction: bool = False
    review_state: str = "pending_review"


@dataclass
class ActualEvent:
    id: str
    project_id: object
    activity_code: str
    status_date: object
    pct_complete: float
    source: str
    observation_id: str


@dataclass
class Transformation:
    """The recorded link from an observation to the ActualEvent it produced (ADR 0001 provenance)."""
    observation_id: str
    actual_event_id: str
    applied_by: str


@dataclass
class ProgressStore:
    observations: dict = field(default_factory=dict)
    actual_events: list = field(default_factory=list)
    transformations: list = field(default_factory=list)
    activity_pct: dict = field(default_factory=dict)
    periods: list = field(default_factory=list)            # B1 status-update cycles

    def purge_project(self, project_id) -> None:
        """D3 erasure: drop ALL progress evidence for a project — observations + actual events (both carry
        project_id), the transformations that link them (Transformation has no project_id, so purge by the
        removed observation/actual ids), the periods, and any activity_pct rows for codes the project owned
        that are no longer referenced by a surviving actual (a code shared with another project is kept)."""
        gone_obs = {oid for oid, o in self.observations.items() if o.project_id == project_id}
        for oid in gone_obs:
            del self.observations[oid]
        proj_actuals = [e for e in self.actual_events if e.project_id == project_id]
        gone_ae = {e.id for e in proj_actuals}
        proj_codes = {e.activity_code for e in proj_actuals}
        self.actual_events = [e for e in self.actual_events if e.project_id != project_id]
        self.transformations = [t for t in self.transformations
                                if t.observation_id not in gone_obs and t.actual_event_id not in gone_ae]
        remaining_codes = {e.activity_code for e in self.actual_events}
        for code in proj_codes - remaining_codes:               # clear only now-orphaned codes (no collision)
            self.activity_pct.pop(code, None)
        self.periods = [p for p in self.periods if getattr(p, "project_id", None) != project_id]


def _status_date(obs: Observation):
    ts = obs.status_ts
    return ts.date() if isinstance(ts, dt.datetime) else ts


def _apply(store: ProgressStore, obs: Observation, *, applied_by: str) -> ActualEvent:
    """Emit ActualEvent(s) for the observation's candidate activities and update applied %C. The
    applied %C never regresses unless the observation is an explicit correction. Records the
    transformation. Touches only the evidence store — never authoring/baseline."""
    sd = _status_date(obs)
    pct = float(obs.est_pct if obs.est_pct is not None else 0.0)
    first = None
    for code in obs.candidate_activity:
        current = store.activity_pct.get(code, 0.0)
        store.activity_pct[code] = pct if obs.correction else max(current, pct)
        ae = ActualEvent(id=str(uuid.uuid4()), project_id=obs.project_id, activity_code=code,
                         status_date=sd, pct_complete=pct, source=obs.source_system, observation_id=obs.id)
        store.actual_events.append(ae)
        store.transformations.append(Transformation(obs.id, ae.id, applied_by))
        first = first or ae
    return first


def ingest(store: ProgressStore, *, project_id, status_ts, source_system, confidence, provenance_uri,
           candidate_activity, est_pct=None, measured_qty=None, location=None, implicated_guid=None,
           correction=False, threshold: float = DEFAULT_THRESHOLD, applied_by=None) -> Observation:
    """Ingest a progress observation. High-confidence (>= threshold) applies immediately; below-threshold
    queues for human review and does NOT touch the schedule. provenance + confidence are mandatory.
    `applied_by` attributes the auto-applied transformation to the entering operator (else the default)."""
    if not provenance_uri:
        raise ValueError("provenance_uri is required on every observation (ADR 0007)")
    if confidence is None:
        raise ValueError("confidence is required on every observation (ADR 0007)")
    if not 0.0 <= float(confidence) <= 1.0:
        raise ValueError(f"confidence must be in [0,1], got {confidence}")
    if est_pct is not None and not 0.0 <= float(est_pct) <= 1.0:
        # Refuse a malformed %C rather than silently clamp, so it can never corrupt the EVM input.
        raise ValueError(f"est_pct (%C) must be in [0,1], got {est_pct}")
    state = "accepted" if confidence >= threshold else "pending_review"
    obs = Observation(id=str(uuid.uuid4()), project_id=project_id, status_ts=status_ts,
                      source_system=source_system, confidence=float(confidence), provenance_uri=provenance_uri,
                      candidate_activity=list(candidate_activity), est_pct=est_pct, measured_qty=measured_qty,
                      location=location, implicated_guid=implicated_guid, correction=correction,
                      review_state=state)
    store.observations[obs.id] = obs
    if state == "accepted":
        _apply(store, obs, applied_by=applied_by or "auto:high-confidence")
    return obs


def approve(store: ProgressStore, obs_id: str, *, approver: str) -> ActualEvent:
    """Human approval of a queued observation → applies it (ActualEvent + %C + recorded transformation)."""
    obs = store.observations[obs_id]
    if obs.review_state != "pending_review":
        raise InvalidReviewTransition(f"cannot approve an observation in state '{obs.review_state}'")
    obs.review_state = "approved"
    return _apply(store, obs, applied_by=approver)


def reject(store: ProgressStore, obs_id: str, *, approver: str) -> None:
    obs = store.observations[obs_id]
    if obs.review_state != "pending_review":
        raise InvalidReviewTransition(f"cannot reject an observation in state '{obs.review_state}'")
    obs.review_state = "rejected"


def review_queue(store: ProgressStore, project_id) -> list:
    return [o for o in store.observations.values()
            if o.project_id == project_id and o.review_state == "pending_review"]


def timeline(store: ProgressStore, project_id) -> list:
    return sorted((e for e in store.actual_events if e.project_id == project_id), key=lambda e: e.status_date)


# --------------------------------------------------------------------------- B1 status-update cycle
APPLIED_STATES = ("accepted", "approved")


def _periods(store: ProgressStore, project_id) -> list:
    return [p for p in store.periods if p.project_id == project_id]


def current_period(store: ProgressStore, project_id):
    """The single OPEN period for the project, or None."""
    return next((p for p in _periods(store, project_id) if p.state == "open"), None)


def period_history(store: ProgressStore, project_id) -> list:
    """All status periods for the project, oldest first (as-of history)."""
    return sorted(_periods(store, project_id), key=lambda p: p.sequence)


def open_period(store: ProgressStore, *, project_id, status_date, by) -> StatusPeriod:
    """Open a new status period. At most one open period per project, and the status date must strictly
    advance past the last closed period (a monotonic update cadence)."""
    if current_period(store, project_id) is not None:
        raise PeriodError("a status period is already open for this project; close it before opening another")
    closed = [p for p in _periods(store, project_id) if p.state == "closed"]
    if closed:
        last = max(closed, key=lambda p: p.status_date)
        if status_date <= last.status_date:
            raise PeriodError(
                f"status date {status_date} must advance past the last closed period ({last.status_date})")
    period = StatusPeriod(id=str(uuid.uuid4()), project_id=project_id, status_date=status_date,
                          state="open", sequence=len(_periods(store, project_id)) + 1, opened_by=by)
    store.periods.append(period)
    return period


def enter_actuals(store: ProgressStore, *, project_id, status_ts, rows, by,
                  threshold: float = DEFAULT_THRESHOLD) -> list:
    """Bulk-enter actuals into the open period. Each row routes through `ingest`: high-confidence applies
    immediately, below-threshold queues for review. Requires an OPEN period (a closed period is immutable).
    A completed activity's actual duration rides on the observation (`measured_qty`) for the re-forecast."""
    period = current_period(store, project_id)
    if period is None:
        raise PeriodError("no open status period — open one before entering actuals")
    out = []
    for row in rows:
        out.append(ingest(
            store, project_id=project_id, status_ts=status_ts, source_system=row.get("source_system", "manual"),
            confidence=row["confidence"], provenance_uri=row["provenance_uri"],
            candidate_activity=[row["activity_code"]], est_pct=row.get("pct"),
            measured_qty=row.get("actual_duration_days"), correction=row.get("correction", False),
            threshold=threshold, applied_by=f"manual:{by}",
        ))
    return out


def uses_periods(store: ProgressStore, project_id) -> bool:
    """True once a project adopts the status-period cadence (has opened ≥1 period)."""
    return any(p.project_id == project_id for p in store.periods)


def close_period(store: ProgressStore, period_id, *, by, at) -> StatusPeriod:
    """Close an open period → immutable + audited thereafter. Refuses a double-close."""
    period = next((p for p in store.periods if p.id == period_id), None)
    if period is None:
        raise PeriodError(f"no such status period: {period_id}")
    if period.state != "open":
        raise PeriodError(f"status period {period_id} is already {period.state}")
    period.state = "closed"
    period.closed_by = by
    period.closed_at = at
    return period


def reforecast_actuals(store: ProgressStore, project) -> dict:
    """The {source_code: {"pct", "actual"}} map feeding `reforecast.reforecast`, built from the APPLIED
    observations only (pending-review rows are excluded until approved). `actual` is the completed
    activity's actual duration (working days); None while in progress. Read-only — never the baseline."""
    latest: dict = {}
    for obs in store.observations.values():
        if obs.project_id != project.id or obs.review_state not in APPLIED_STATES:
            continue
        for code in obs.candidate_activity:
            prev = latest.get(code)
            if prev is None or _status_date(obs) >= _status_date(prev):
                latest[code] = obs
    out: dict = {}
    codes = {a.source_code for a in project.activities}
    for code, obs in latest.items():
        if code not in codes:
            continue
        pct = float(store.activity_pct.get(code, 0.0))
        actual = float(obs.measured_qty) if (pct >= 1.0 and obs.measured_qty is not None) else None
        out[code] = {"pct": pct, "actual": actual}
    return out


def activity_pct(store: ProgressStore) -> dict:
    return dict(store.activity_pct)


def earned_value(project, pct_by_code: dict) -> float:
    """Earned value in budgeted activity-days = Σ activity (%C × duration). The EV input EVM consumes."""
    return float(sum(pct_by_code.get(a.source_code, 0.0) * a.duration_days for a in project.activities))
