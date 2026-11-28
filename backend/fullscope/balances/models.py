"""The balance table: one amount per account per date."""

from datetime import date, datetime

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from fullscope.db import Base


class Balance(Base):
    __tablename__ = "balance"
    __table_args__ = (UniqueConstraint("account_id", "date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # The database deletes an account's balances with it.
    account_id: Mapped[int] = mapped_column(ForeignKey("account.id", ondelete="CASCADE"))
    date: Mapped[date]
    # Integer minor units of the account's currency (ADR-0004).
    amount_minor: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
