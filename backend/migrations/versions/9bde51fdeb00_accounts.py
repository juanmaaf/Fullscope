"""accounts

Revision ID: 9bde51fdeb00
Revises: 0fb0ad6ba6d7
Create Date: 2026-11-28 21:29:36.114049
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9bde51fdeb00"
down_revision: str | Sequence[str] | None = "0fb0ad6ba6d7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "account",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("type", sa.String(20), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("uq_account_name", "account", [sa.text("lower(name)")], unique=True)
