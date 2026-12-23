"""fund rows

Revision ID: a6d3f1b8e257
Revises: e7c2a5f8d104
Create Date: 2026-12-23 23:00:00.000000

The staged rows of a fund operations file, and their entries (#204, ADR-0025). Only new tables.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a6d3f1b8e257"
down_revision: str | Sequence[str] | None = "e7c2a5f8d104"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "fund_row",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "batch_id",
            sa.Integer(),
            sa.ForeignKey("import_batch.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("operation_date", sa.Date(), nullable=False),
        sa.Column("settlement_date", sa.Date(), nullable=False),
        sa.Column("order_number", sa.String(12), nullable=False, unique=True),
        sa.Column("market", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("isin", sa.String(12), nullable=False),
        sa.Column("fund", sa.Text(), nullable=False),
        sa.Column("units", sa.String(30), nullable=False),
        sa.Column("price", sa.String(30), nullable=False),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
        sa.Column("skipped", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "fund_row_entry",
        sa.Column(
            "fund_row_id",
            sa.Integer(),
            sa.ForeignKey("fund_row.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "entry_id",
            sa.Integer(),
            sa.ForeignKey("entry.id", ondelete="CASCADE"),
            primary_key=True,
            index=True,
        ),
        sa.Column("linked", sa.Boolean(), nullable=False),
    )
