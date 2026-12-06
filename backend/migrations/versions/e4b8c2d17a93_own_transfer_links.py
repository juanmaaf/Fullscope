"""own transfer links

Revision ID: e4b8c2d17a93
Revises: c3f7a9d14e28
Create Date: 2026-12-07 12:00:00.000000

Marks rows linked to an entry they didn't create (#137). Existing rows created their entries.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e4b8c2d17a93"
down_revision: str | Sequence[str] | None = "c3f7a9d14e28"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("import_row") as batch:
        batch.add_column(
            sa.Column("linked", sa.Boolean(), nullable=False, server_default=sa.false())
        )
