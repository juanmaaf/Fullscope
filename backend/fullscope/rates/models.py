"""The base currency (one row) and exchange rates."""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from fullscope.db import Base


class BaseCurrency(Base):
    __tablename__ = "base_currency"
    # One row at most: the id is always 1.
    __table_args__ = (CheckConstraint("id = 1"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(3))
    set_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ExchangeRate(Base):
    """1 unit of `currency` = `rate` units of the base currency, from `date` on."""

    __tablename__ = "exchange_rate"
    __table_args__ = (UniqueConstraint("currency", "date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    currency: Mapped[str] = mapped_column(String(3))
    date: Mapped[date]
    # Exact decimal text, never REAL (ADR-0010).
    rate: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
