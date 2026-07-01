# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Observation / evidence entities (ADR 0001/0007): append-only, confidence-scored.

These NEVER overwrite an authoring entity. A ProgressObservation references activities only by
value (candidate_activity / implicated_guid), so persisting evidence cannot mutate the schedule.
Every observation carries its own provenance (source_system + provenance_uri), so "where did this
number come from?" is answerable from the single row.
"""
from __future__ import annotations

import datetime as dt
import uuid
from typing import Optional

from sqlalchemy import Date, DateTime, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, uuid_pk


class ActualEvent(Base):
    __tablename__ = "actual_event"

    id: Mapped[uuid.UUID] = uuid_pk()
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activity.id"), nullable=False, index=True
    )
    status_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    actual_start: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    actual_finish: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    pct_complete: Mapped[Optional[float]] = mapped_column(Numeric, nullable=True)
    source: Mapped[Optional[str]] = mapped_column(String, nullable=True)


class ProgressObservation(Base):
    __tablename__ = "progress_observation"

    id: Mapped[uuid.UUID] = uuid_pk()
    status_ts: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False)
    source_system: Mapped[str] = mapped_column(String, nullable=False)
    measured_qty: Mapped[Optional[float]] = mapped_column(Numeric, nullable=True)
    est_pct: Mapped[Optional[float]] = mapped_column(Numeric, nullable=True)
    confidence: Mapped[float] = mapped_column(Numeric, nullable=False)  # NOT NULL (ADR 0007)
    review_state: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    location: Mapped[Optional[list]] = mapped_column(JSONB, nullable=True)
    implicated_guid: Mapped[Optional[list]] = mapped_column(JSONB, nullable=True)
    candidate_activity: Mapped[Optional[list]] = mapped_column(JSONB, nullable=True)
    provenance_uri: Mapped[str] = mapped_column(String, nullable=False)  # NOT NULL (ADR 0007)


class ProgressState(Base):
    """Track B.1 — durable snapshot of the in-memory ProgressStore aggregate, one row per project (the
    project's observations + actuals + transformations + status-periods + activity_pct, serialized to JSONB).
    Load-on-init + flush-after-write makes the reality-capture/status-update state survive a restart; the
    per-project row also scopes erasure (D3). Normalized per-row tables are a future query/RLS enhancement."""

    __tablename__ = "progress_state"

    project_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime, nullable=False, default=lambda: dt.datetime.now(dt.timezone.utc).replace(tzinfo=None))


class AuditEvent(Base):
    """Claims-grade audit trail (A7a / ADR 0006): one row per state-changing action, with provenance —
    who (actor), in which tenant, what (action), to which entity, when, and the detail. Append-only."""

    __tablename__ = "audit_event"

    id: Mapped[uuid.UUID] = uuid_pk()
    ts: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False, default=lambda: dt.datetime.now(dt.timezone.utc).replace(tzinfo=None))
    actor: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    tenant: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    action: Mapped[str] = mapped_column(String, nullable=False)
    entity_type: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    entity_id: Mapped[Optional[str]] = mapped_column(String, nullable=True, index=True)
    detail: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)


class ModelElement(Base):
    __tablename__ = "model_element"

    id: Mapped[uuid.UUID] = uuid_pk()
    ifc_guid: Mapped[str] = mapped_column(String, nullable=False, index=True)
    ifc_class: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    geometry_ptr: Mapped[Optional[str]] = mapped_column(String, nullable=True)


class LocationZone(Base):
    """Project -> building -> level -> area hierarchy (LBMS-aligned)."""

    __tablename__ = "location_zone"

    id: Mapped[uuid.UUID] = uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id"), nullable=False, index=True
    )
    parent_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("location_zone.id"), nullable=True
    )
    kind: Mapped[Optional[str]] = mapped_column(String, nullable=True)  # building/level/area
    name: Mapped[str] = mapped_column(String, nullable=False)


class RiskDriver(Base):
    __tablename__ = "risk_driver"

    id: Mapped[uuid.UUID] = uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String, nullable=True)


class Issue(Base):
    """BCF-style issue."""

    __tablename__ = "issue"

    id: Mapped[uuid.UUID] = uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id"), nullable=False, index=True
    )
    guid: Mapped[Optional[str]] = mapped_column(String, nullable=True, index=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[Optional[str]] = mapped_column(String, nullable=True)


class DocumentReference(Base):
    __tablename__ = "document_reference"

    id: Mapped[uuid.UUID] = uuid_pk()
    uri: Mapped[str] = mapped_column(String, nullable=False)
    kind: Mapped[Optional[str]] = mapped_column(String, nullable=True)
