"""categories

Revision ID: 7b1c4e9a2d60
Revises: 5d2e8a41c7f3
Create Date: 2026-12-06 14:30:00.000000

Adds the category table with the defaults, and lets a posting point to a category (#118).
"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "7b1c4e9a2d60"
down_revision: str | Sequence[str] | None = "5d2e8a41c7f3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (key, PGC parent). The frontend translates each key until the user renames it.
DEFAULTS = [
    ("groceries", "602"),
    ("rent", "621"),
    ("home_maintenance", "622"),
    ("professional_services", "623"),
    ("transport", "624"),
    ("insurance", "625"),
    ("bank_fees", "626"),
    ("utilities", "628"),
    ("phone_internet", "629"),
    ("eating_out", "629"),
    ("leisure", "629"),
    ("clothing", "629"),
    ("health", "629"),
    ("education", "629"),
    ("other_expenses", "629"),
    ("local_taxes", "631"),
    ("loan_interest", "662"),
    ("gifts_given", "678"),
    ("salary", "705"),
    ("public_benefits", "740"),
    ("rental_income", "752"),
    ("dividends", "760"),
    ("interest", "762"),
    ("other_income", "778"),
]


def upgrade() -> None:
    category = op.create_table(
        "category",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("default_key", sa.String(40), nullable=True, unique=True),
        sa.Column("name", sa.String(100), nullable=True),
        sa.Column("name_key", sa.String(100), nullable=True, unique=True),
        sa.Column("parent_code", sa.String(10), nullable=False),
        sa.Column("hidden", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "default_key IS NOT NULL OR name IS NOT NULL", name="ck_category_has_a_name"
        ),
    )
    now = datetime.now(UTC)
    op.bulk_insert(
        category,
        [
            {"default_key": key, "parent_code": parent, "hidden": False, "created_at": now}
            for key, parent in DEFAULTS
        ],
    )
    with op.batch_alter_table("posting") as batch:
        batch.add_column(
            sa.Column(
                "category_id",
                sa.Integer(),
                sa.ForeignKey("category.id", name="fk_posting_category", ondelete="RESTRICT"),
                nullable=True,
            )
        )
        batch.drop_constraint("ck_posting_one_target", type_="check")
        batch.create_check_constraint(
            "ck_posting_one_target",
            "(account_id IS NOT NULL) + (system_code IS NOT NULL) + (category_id IS NOT NULL) = 1",
        )
        batch.create_index("ix_posting_category_id", ["category_id"])
