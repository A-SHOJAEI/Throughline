# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Add the audit_event table (A7a claims-grade audit log).

Revision ID: 0006_audit_event
Revises: 0005_project_tenant
"""
from __future__ import annotations

from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "0006_audit_event"
down_revision: Union[str, None] = "0005_project_tenant"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_event",
        sa.Column("id", UUID(as_uuid=True), nullable=False),
        sa.Column("ts", sa.DateTime(), nullable=False),
        sa.Column("actor", sa.String(), nullable=True),
        sa.Column("tenant", sa.String(), nullable=True),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("entity_type", sa.String(), nullable=True),
        sa.Column("entity_id", sa.String(), nullable=True),
        sa.Column("detail", JSONB(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_event")),
    )
    op.create_index(op.f("ix_audit_event_entity_id"), "audit_event", ["entity_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_audit_event_entity_id"), table_name="audit_event")
    op.drop_table("audit_event")
