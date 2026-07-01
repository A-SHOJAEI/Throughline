# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Add the progress_state table (Track B.1 — durable progress aggregate snapshot, one row per project).

Revision ID: 0007_progress_state
Revises: 0006_audit_event
"""
from __future__ import annotations

from typing import Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision: str = "0007_progress_state"
down_revision: Union[str, None] = "0006_audit_event"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "progress_state",
        sa.Column("project_id", UUID(as_uuid=True), nullable=False),
        sa.Column("payload", JSONB(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("project_id", name=op.f("pk_progress_state")),
    )


def downgrade() -> None:
    op.drop_table("progress_state")
