"""confirm imported rows

Revision ID: 8a4d2f7e9c15
Revises: 3e8f1a6c2b47
Create Date: 2026-12-06 23:00:00.000000

Links staged rows to their entries, marks skipped rows, and keeps a batch's closing
balance and the balance record it created (#135). Existing rows get no entry, not skipped;
existing batches get no closing balance (it wasn't kept before).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8a4d2f7e9c15"
down_revision: str | Sequence[str] | None = "3e8f1a6c2b47"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("import_batch") as batch:
        batch.add_column(sa.Column("closing_balance_minor", sa.Integer(), nullable=True))
        batch.add_column(
            sa.Column(
                "balance_id",
                sa.Integer(),
                sa.ForeignKey("balance.id", name="fk_import_batch_balance", ondelete="SET NULL"),
                nullable=True,
            )
        )
    with op.batch_alter_table("import_row") as batch:
        batch.add_column(
            sa.Column(
                "entry_id",
                sa.Integer(),
                sa.ForeignKey("entry.id", name="fk_import_row_entry", ondelete="SET NULL"),
                nullable=True,
            )
        )
        batch.add_column(
            sa.Column("skipped", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch.create_index("ix_import_row_entry_id", ["entry_id"])
