"""money in transit

Revision ID: f2a9c4e71b38
Revises: e4b8c2d17a93
Create Date: 2026-12-07 18:00:00.000000

Links the later half of an own transfer in transit to the earlier half (#138).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "f2a9c4e71b38"
down_revision: str | Sequence[str] | None = "e4b8c2d17a93"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Plain SQL, not batch mode: batch mode rebuilds the table, and with foreign keys on,
    # dropping the old entry table would cascade to every posting. SQLite can add a column
    # with a foreign key when its default is NULL; Alembic only offers that through batch.
    op.execute(
        "ALTER TABLE entry ADD COLUMN transit_of_id INTEGER "
        "CONSTRAINT fk_entry_transit_of REFERENCES entry (id) ON DELETE CASCADE"
    )
    op.create_index("ix_entry_transit_of_id", "entry", ["transit_of_id"])
