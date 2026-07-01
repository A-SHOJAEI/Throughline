# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The element <-> activity <-> cost-code <-> zone mapping (ADR 0007).

A first-class many-to-many table — the durable 4D/5D identity chain — never a single FK. Each row
is weighted, confidence-scored, and effective-dated so progress roll-ups are auditable over time.
"""
from __future__ import annotations

import datetime as dt
import uuid
from typing import Optional

from sqlalchemy import Date, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, uuid_pk


class ElementActivityMap(Base):
    __tablename__ = "element_activity_map"

    id: Mapped[uuid.UUID] = uuid_pk()
    bim_guid: Mapped[str] = mapped_column(String, nullable=False, index=True)
    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activity.id"), nullable=False, index=True
    )
    cost_code: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    zone_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        ForeignKey("location_zone.id"), nullable=True
    )
    weight: Mapped[float] = mapped_column(Numeric, nullable=False, default=1)
    confidence: Mapped[float] = mapped_column(Numeric, nullable=False, default=1)
    effective_date: Mapped[Optional[dt.date]] = mapped_column(Date, nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String, nullable=True)
