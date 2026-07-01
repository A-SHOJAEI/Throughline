# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Add project.tenant_id for multi-tenancy (A4b).

Revision ID: 0005_project_tenant
Revises: 0004_narrative_run
"""
from __future__ import annotations

from typing import Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_project_tenant"
down_revision: Union[str, None] = "0004_narrative_run"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("project", sa.Column("tenant_id", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("project", "tenant_id")
