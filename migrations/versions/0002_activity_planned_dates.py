# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""add activity planned dates

Revision ID: 0002_planned_dates
Revises: 40f054dc4577
Create Date: 2026-05-31

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0002_planned_dates"
down_revision: Union[str, None] = "40f054dc4577"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("activity", sa.Column("planned_start", sa.DateTime(), nullable=True))
    op.add_column("activity", sa.Column("planned_finish", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("activity", "planned_finish")
    op.drop_column("activity", "planned_start")
