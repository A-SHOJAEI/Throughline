# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""add narrative_run (pending-approval orchestration store)

Revision ID: 0004_narrative_run
Revises: 7eb904fb45ce
Create Date: 2026-06-02 00:00:00.000000

Hand-written (ADR 0009): persists the deterministic snapshot of a gated narrative run so the
human-in-the-loop approval breakpoint is durable in the audited relational store. Column types mirror
the canonical baseline_version table so models <-> head stay drift-free.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0004_narrative_run'
down_revision: Union[str, None] = '7eb904fb45ce'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'narrative_run',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('snapshot', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('approver', sa.String(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_narrative_run')),
    )


def downgrade() -> None:
    op.drop_table('narrative_run')
