"""balances

Revision ID: c9fb72b6e58c
Revises: 9bde51fdeb00
Create Date: 2026-11-28 21:40:01.849338
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c9fb72b6e58c"
down_revision: str | Sequence[str] | None = "9bde51fdeb00"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "balance",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "account_id",
            sa.Integer(),
            sa.ForeignKey("account.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("account_id", "date"),
    )
