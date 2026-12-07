"""The budget limit table (ADR-0023): one row per target and month it changes from."""

from datetime import date

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from fullscope.db import Base


class BudgetLimit(Base):
    __tablename__ = "budget_limit"
    __table_args__ = (
        CheckConstraint(
            "(category_id IS NULL) != (line IS NULL)", name="ck_budget_limit_one_target"
        ),
        Index(
            "ux_budget_limit_category_month",
            "category_id",
            "month",
            unique=True,
            sqlite_where=text("category_id IS NOT NULL"),
        ),
        Index(
            "ux_budget_limit_line_month",
            "line",
            "month",
            unique=True,
            sqlite_where=text("line IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # Deleting or merging a category deletes its limits (categories.service).
    category_id: Mapped[int | None] = mapped_column(ForeignKey("category.id", ondelete="CASCADE"))
    line: Mapped[str | None] = mapped_column(String(10))  # a PGC 6 parent code, or 629.EF
    month: Mapped[date]  # its first day
    # Integer minor units of the base currency, which never changes once set (ADR-0004);
    # None removes the limit from `month` on.
    amount_minor: Mapped[int | None]
