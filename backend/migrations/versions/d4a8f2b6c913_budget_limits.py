"""budget limits

Revision ID: d4a8f2b6c913
Revises: a7d3e5f91c42
Create Date: 2026-12-07 21:00:00.000000

Monthly limits on expense categories, PGC 6 parents or cash spending (ADR-0023, #181).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4a8f2b6c913"
down_revision: str | Sequence[str] | None = "a7d3e5f91c42"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "budget_limit",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "category_id",
            sa.Integer(),
            sa.ForeignKey("category.id", name="fk_budget_limit_category", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("line", sa.String(10), nullable=True),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("amount_minor", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "(category_id IS NULL) != (line IS NULL)", name="ck_budget_limit_one_target"
        ),
    )
    op.create_index(
        "ux_budget_limit_category_month",
        "budget_limit",
        ["category_id", "month"],
        unique=True,
        sqlite_where=sa.text("category_id IS NOT NULL"),
    )
    op.create_index(
        "ux_budget_limit_line_month",
        "budget_limit",
        ["line", "month"],
        unique=True,
        sqlite_where=sa.text("line IS NOT NULL"),
    )
