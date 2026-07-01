# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Orchestration persistence (ADR 0009): the durable record of narrative-pipeline runs.

A NarrativeRun stores the deterministic snapshot of a gated run so a pending-approval narrative
survives across sessions/requests — the human-in-the-loop breakpoint is durable, persisted in the
audited relational store rather than an in-memory or framework checkpoint (ADR 0009). The snapshot is
byte-stable (canonical JSON) for audit.
"""
from __future__ import annotations

import datetime as dt
import uuid
from typing import Optional

from sqlalchemy import DateTime, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..baseline import canonical_bytes
from ..db import Base, uuid_pk


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


class NarrativeRun(Base):
    __tablename__ = "narrative_run"

    id: Mapped[uuid.UUID] = uuid_pk()
    status: Mapped[str] = mapped_column(String, nullable=False, default="awaiting_approval")
    snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    approver: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False, default=_utcnow)

    def snapshot_bytes(self) -> bytes:
        """Byte-stable canonical encoding of the run snapshot (audit trail)."""
        return canonical_bytes(self.snapshot)
