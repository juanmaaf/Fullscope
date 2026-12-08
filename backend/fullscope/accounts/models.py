"""The account table."""

from datetime import datetime

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from fullscope.db import Base


class Account(Base):
    __tablename__ = "account"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    # name.casefold(): names are unique ignoring case, in any alphabet. SQLite's
    # lower() folds ASCII only, so the rule lives in Python and the index here.
    name_key: Mapped[str] = mapped_column(String(100), unique=True)
    type: Mapped[str] = mapped_column(String(20))
    currency: Mapped[str] = mapped_column(String(3))
    # A fund's reference data, shown and never in a calculation (ADR-0018).
    isin: Mapped[str | None] = mapped_column(String(12))
    units: Mapped[str | None] = mapped_column(String(30))  # a decimal string
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
