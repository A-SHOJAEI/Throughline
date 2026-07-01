# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Authoring / control entities (ADR 0001): the as-planned network, baselines and forecasts.

These are kept strictly separate from the observation/evidence entities — one never overwrites
the other (see models/observation.py).
"""
from __future__ import annotations

import datetime as dt
import uuid
from typing import Optional

from sqlalchemy import (
    Date,
    DateTime,
    Enum as SAEnum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    event,
)
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..baseline import canonical_bytes
from ..db import Base, uuid_pk
from ..errors import BaselineImmutableError
from .enums import CodeSystem, ConstraintType, RelationshipType


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


class Project(Base):
    __tablename__ = "project"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String, nullable=False)
    data_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="active")
    # Owning tenant (A4b multi-tenancy); nullable for legacy single-tenant data.
    tenant_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)

    activities: Mapped[list["Activity"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    calendars: Mapped[list["Calendar"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    wbs_nodes: Mapped[list["WBSNode"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    relationships: Mapped[list["Relationship"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class WBSNode(Base):
    __tablename__ = "wbs_node"

    id: Mapped[uuid.UUID] = uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id"), nullable=False, index=True
    )
    parent_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("wbs_node.id"), nullable=True
    )
    code: Mapped[str] = mapped_column(String, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)

    project: Mapped["Project"] = relationship(back_populates="wbs_nodes")
    parent: Mapped[Optional["WBSNode"]] = relationship(remote_side="WBSNode.id")


class Calendar(Base):
    __tablename__ = "calendar"

    id: Mapped[uuid.UUID] = uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    # 7-element Mon..Sun working-day mask, and a list of {date, working, name} exceptions.
    workweek_mask: Mapped[list[bool]] = mapped_column(JSONB, nullable=False, default=list)
    exceptions: Mapped[list[dict]] = mapped_column(JSONB, nullable=False, default=list)

    project: Mapped["Project"] = relationship(back_populates="calendars")


class Activity(Base):
    __tablename__ = "activity"

    id: Mapped[uuid.UUID] = uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id"), nullable=False, index=True
    )
    source_code: Mapped[str] = mapped_column(String, nullable=False)  # original task_id/code
    name: Mapped[str] = mapped_column(String, nullable=False)
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    calendar_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("calendar.id"), nullable=True
    )
    wbs_id: Mapped[Optional[uuid.UUID]] = mapped_column(ForeignKey("wbs_node.id"), nullable=True)
    type: Mapped[Optional[str]] = mapped_column(String, nullable=True)  # task/milestone/...
    constraint_type: Mapped[Optional[ConstraintType]] = mapped_column(
        SAEnum(ConstraintType, native_enum=False, length=4, name="constraint_type"), nullable=True
    )
    constraint_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    # Planned dates as imported from the source schedule (the CPM kernel computes ES/EF/LS/LF
    # separately; these preserve the source's as-planned dates for fidelity + round-trip).
    planned_start: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)
    planned_finish: Mapped[Optional[dt.datetime]] = mapped_column(DateTime, nullable=True)

    project: Mapped["Project"] = relationship(back_populates="activities")
    calendar: Mapped[Optional["Calendar"]] = relationship()
    wbs: Mapped[Optional["WBSNode"]] = relationship()


class Relationship(Base):
    """A first-class precedence link (NOT an attribute of Activity)."""

    __tablename__ = "relationship"

    id: Mapped[uuid.UUID] = uuid_pk()
    project_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("project.id"), nullable=True, index=True
    )
    predecessor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activity.id"), nullable=False, index=True
    )
    successor_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activity.id"), nullable=False, index=True
    )
    type: Mapped[RelationshipType] = mapped_column(
        SAEnum(RelationshipType, native_enum=False, length=2, name="relationship_type"),
        nullable=False,
        default=RelationshipType.FS,
    )
    lag_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    calendar_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("calendar.id"), nullable=True
    )

    predecessor: Mapped["Activity"] = relationship(foreign_keys=[predecessor_id])
    successor: Mapped["Activity"] = relationship(foreign_keys=[successor_id])
    calendar: Mapped[Optional["Calendar"]] = relationship()
    project: Mapped[Optional["Project"]] = relationship(back_populates="relationships")


class Resource(Base):
    __tablename__ = "resource"

    id: Mapped[uuid.UUID] = uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    type: Mapped[Optional[str]] = mapped_column(String, nullable=True)


class ResourceAssignment(Base):
    __tablename__ = "resource_assignment"

    id: Mapped[uuid.UUID] = uuid_pk()
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activity.id"), nullable=False, index=True
    )
    resource_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("resource.id"), nullable=False, index=True
    )
    units: Mapped[Optional[float]] = mapped_column(Numeric, nullable=True)


class CostAccount(Base):
    __tablename__ = "cost_account"

    id: Mapped[uuid.UUID] = uuid_pk()
    code_system: Mapped[CodeSystem] = mapped_column(
        SAEnum(CodeSystem, native_enum=False, length=16, name="code_system"), nullable=False
    )
    code: Mapped[str] = mapped_column(String, nullable=False)


class BaselineVersion(Base):
    __tablename__ = "baseline_version"

    id: Mapped[uuid.UUID] = uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id"), nullable=False, index=True
    )
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False, default=_utcnow)
    status: Mapped[str] = mapped_column(String, nullable=False, default="draft")
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    approvals: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)

    project: Mapped["Project"] = relationship()

    def snapshot_bytes(self) -> bytes:
        """Byte-stable canonical encoding of the immutable snapshot (ADR 0001)."""
        return canonical_bytes(self.snapshot)


@event.listens_for(BaselineVersion, "before_update")
def _reject_mutation_of_approved_baseline(mapper, connection, target: BaselineVersion) -> None:
    """ADR 0001: an approved baseline is immutable. Reject any UPDATE to a row that was already
    approved, while still allowing the draft -> approved transition itself."""
    hist = sa_inspect(target).attrs.status.history
    if hist.deleted:
        prior_status = hist.deleted[0]
    elif hist.unchanged:
        prior_status = hist.unchanged[0]
    else:
        prior_status = None
    if prior_status == "approved":
        raise BaselineImmutableError(
            "approved BaselineVersion is immutable; re-baselining is an explicit, logged action"
        )


class ForecastVersion(Base):
    __tablename__ = "forecast_version"

    id: Mapped[uuid.UUID] = uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id"), nullable=False, index=True
    )
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False, default=_utcnow)
    data_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="draft")
    payload: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)


class Scenario(Base):
    __tablename__ = "scenario"

    id: Mapped[uuid.UUID] = uuid_pk()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String, nullable=True)
