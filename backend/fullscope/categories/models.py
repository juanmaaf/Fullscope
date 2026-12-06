"""The category table."""

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from fullscope.db import Base


class Category(Base):
    __tablename__ = "category"
    __table_args__ = (
        CheckConstraint(
            "default_key IS NOT NULL OR name IS NOT NULL", name="ck_category_has_a_name"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # A default's key ("groceries"): the frontend translates it until the user renames it.
    default_key: Mapped[str | None] = mapped_column(String(40), unique=True)
    name: Mapped[str | None] = mapped_column(String(100))  # None: the translated default
    # name.casefold(), as for accounts: typed names are unique ignoring case.
    name_key: Mapped[str | None] = mapped_column(String(100), unique=True)
    parent_code: Mapped[str] = mapped_column(String(10))  # one of chart.CATEGORY_PARENTS
    hidden: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
