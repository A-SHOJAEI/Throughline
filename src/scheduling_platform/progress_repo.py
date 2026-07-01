# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Track B.1 — serialize the in-memory ProgressStore aggregate to/from a JSON-able per-project snapshot
(persisted in the `progress_state` table by SqlAlchemyStore). Round-trips the progress dataclasses exactly,
including dates/datetimes (iso strings) and the project_id (UUID). The `progress` module + its semantics are
untouched — this is a save/load layer around the aggregate."""
from __future__ import annotations

import datetime as dt
import uuid

from . import progress as P


def _ser(v):
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    if isinstance(v, uuid.UUID):
        return str(v)
    return v


def _date(s):
    """Reconstruct a date or datetime from an iso string (len-10 'YYYY-MM-DD' → date, else datetime)."""
    if s is None or not isinstance(s, str):
        return s
    return dt.date.fromisoformat(s) if len(s) == 10 else dt.datetime.fromisoformat(s)


def _pid(s):
    return uuid.UUID(s) if isinstance(s, str) else s


def _obs_to(o):
    return {"id": o.id, "project_id": _ser(o.project_id), "status_ts": _ser(o.status_ts),
            "source_system": o.source_system, "confidence": o.confidence, "provenance_uri": o.provenance_uri,
            "candidate_activity": list(o.candidate_activity), "est_pct": o.est_pct,
            "measured_qty": o.measured_qty, "location": o.location, "implicated_guid": o.implicated_guid,
            "correction": o.correction, "review_state": o.review_state}


def _obs_from(d):
    return P.Observation(id=d["id"], project_id=_pid(d["project_id"]), status_ts=_date(d["status_ts"]),
                         source_system=d["source_system"], confidence=d["confidence"],
                         provenance_uri=d["provenance_uri"], candidate_activity=d["candidate_activity"],
                         est_pct=d.get("est_pct"), measured_qty=d.get("measured_qty"),
                         location=d.get("location"), implicated_guid=d.get("implicated_guid"),
                         correction=d.get("correction", False),
                         review_state=d.get("review_state", "pending_review"))


def _ae_to(a):
    return {"id": a.id, "project_id": _ser(a.project_id), "activity_code": a.activity_code,
            "status_date": _ser(a.status_date), "pct_complete": a.pct_complete, "source": a.source,
            "observation_id": a.observation_id}


def _ae_from(d):
    return P.ActualEvent(id=d["id"], project_id=_pid(d["project_id"]), activity_code=d["activity_code"],
                         status_date=_date(d["status_date"]), pct_complete=d["pct_complete"],
                         source=d["source"], observation_id=d["observation_id"])


def _pp_to(p):
    return {"id": p.id, "project_id": _ser(p.project_id), "status_date": _ser(p.status_date),
            "state": p.state, "sequence": p.sequence, "opened_by": p.opened_by,
            "closed_by": p.closed_by, "closed_at": _ser(p.closed_at)}


def _pp_from(d):
    return P.StatusPeriod(id=d["id"], project_id=_pid(d["project_id"]), status_date=_date(d["status_date"]),
                          state=d.get("state", "open"), sequence=d.get("sequence", 0),
                          opened_by=d.get("opened_by"), closed_by=d.get("closed_by"),
                          closed_at=_date(d.get("closed_at")))


def _tr_to(t):
    return {"observation_id": t.observation_id, "actual_event_id": t.actual_event_id,
            "applied_by": t.applied_by}


def _tr_from(d):
    return P.Transformation(observation_id=d["observation_id"], actual_event_id=d["actual_event_id"],
                            applied_by=d["applied_by"])


def dump_project(store: P.ProgressStore, project_id) -> dict:
    """The project's slice of the aggregate (its observations + actuals + the transformations linking them +
    its periods + the activity_pct codes it owns), JSON-able for the progress_state.payload column."""
    obs_ids = {o.id for o in store.observations.values() if o.project_id == project_id}
    actuals = [a for a in store.actual_events if a.project_id == project_id]
    ae_ids = {a.id for a in actuals}
    codes = {a.activity_code for a in actuals}
    return {
        "observations": [_obs_to(o) for o in store.observations.values() if o.project_id == project_id],
        "actual_events": [_ae_to(a) for a in actuals],
        "transformations": [_tr_to(t) for t in store.transformations
                            if t.observation_id in obs_ids or t.actual_event_id in ae_ids],
        "periods": [_pp_to(p) for p in store.periods if p.project_id == project_id],
        "activity_pct": {c: store.activity_pct[c] for c in codes if c in store.activity_pct},
    }


def load_into(store: P.ProgressStore, project_id, payload: dict) -> None:
    """Merge a project's snapshot back into a (live) ProgressStore — used on hydrate."""
    for d in payload.get("observations", []):
        o = _obs_from(d)
        store.observations[o.id] = o
    for d in payload.get("actual_events", []):
        store.actual_events.append(_ae_from(d))
    for d in payload.get("transformations", []):
        store.transformations.append(_tr_from(d))
    for d in payload.get("periods", []):
        store.periods.append(_pp_from(d))
    store.activity_pct.update(payload.get("activity_pct", {}))
