"""month close

Revision ID: a7d3e5f91c42
Revises: f2a9c4e71b38
Create Date: 2026-12-07 22:00:00.000000

The closed date (#139). Created empty: nothing is closed after the upgrade.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7d3e5f91c42"
down_revision: str | Sequence[str] | None = "f2a9c4e71b38"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "month_close",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("closed_through", sa.Date(), nullable=True),
    )
