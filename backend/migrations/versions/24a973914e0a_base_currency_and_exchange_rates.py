"""base currency and exchange rates

Revision ID: 24a973914e0a
Revises: c9fb72b6e58c
Create Date: 2026-11-28 21:55:36.269187
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "24a973914e0a"
down_revision: str | Sequence[str] | None = "c9fb72b6e58c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "base_currency",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(3), nullable=False),
        sa.Column("set_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("id = 1"),
    )
    op.create_table(
        "exchange_rate",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("rate", sa.String(40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("currency", "date"),
    )
