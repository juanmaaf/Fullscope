"""fund columns

Revision ID: e7c2a5f8d104
Revises: d4a8f2b6c913
Create Date: 2026-12-08 10:00:00.000000

A 133 posting names its fund; a fund keeps its ISIN and units (#203, ADR-0018). Nothing to move.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "e7c2a5f8d104"
down_revision: str | Sequence[str] | None = "d4a8f2b6c913"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Plain SQL, not batch mode: batch mode rebuilds the table, and with foreign keys on,
    # dropping the old account or entry table would cascade (see f2a9c4e71b38). SQLite adds
    # a column with a foreign key and a CHECK when its default is NULL, and checks existing
    # rows: no posting goes to 133 yet.
    op.execute(
        "ALTER TABLE posting ADD COLUMN fund_account_id INTEGER "
        "CONSTRAINT fk_posting_fund_account REFERENCES account (id) ON DELETE RESTRICT "
        "CONSTRAINT ck_posting_fund_on_133 "
        "CHECK ((fund_account_id IS NOT NULL) = (system_code IS NOT NULL AND system_code = '133'))"
    )
    op.create_index("ix_posting_fund_account_id", "posting", ["fund_account_id"])
    op.execute("ALTER TABLE account ADD COLUMN isin VARCHAR(12)")
    op.execute("ALTER TABLE account ADD COLUMN units VARCHAR(30)")
