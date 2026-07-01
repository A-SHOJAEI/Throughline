# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Declarative base + shared metadata for the canonical store (ADR 0002: PostgreSQL).

A naming convention is set on the MetaData so every index/constraint gets a deterministic name.
That is what makes Alembic autogenerate stable and the "no drift" contract test meaningful.
"""
from __future__ import annotations

import uuid

from sqlalchemy import MetaData
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def uuid_pk() -> Mapped[uuid.UUID]:
    """A UUID primary key generated client-side so the value is available right after flush."""
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
