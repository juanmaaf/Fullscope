"""balance offers

Revision ID: b5e1d7c3a920
Revises: a7d3e5f91c42
Create Date: 2026-12-07 20:00:00.000000

An import offers the file's balance on a day where the user recorded another (#180).
Existing batches get none: the rows they already staged aren't checked again.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b5e1d7c3a920"
down_revision: str | Sequence[str] | None = "a7d3e5f91c42"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("import_batch") as batch:
        batch.add_column(
            sa.Column("balance_offers", sa.JSON(), nullable=False, server_default="[]")
        )
