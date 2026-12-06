"""The entry and posting tables (ADR-0015)."""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from fullscope.db import Base


class Entry(Base):
    __tablename__ = "entry"

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date]
    template: Mapped[str] = mapped_column(String(30))  # "manual" until #119 adds the rest
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    postings: Mapped[list[Posting]] = relationship(cascade="all, delete-orphan")


class Posting(Base):
    """Posts to a user's account or to a system account, never both."""

    __tablename__ = "posting"
    # Named: Alembic's batch mode on SQLite drops unnamed CHECK constraints.
    __table_args__ = (
        CheckConstraint(
            "(account_id IS NULL) != (system_code IS NULL)", name="ck_posting_one_target"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # The database deletes an entry's postings with it.
    entry_id: Mapped[int] = mapped_column(ForeignKey("entry.id", ondelete="CASCADE"), index=True)
    # An account with postings can't be deleted.
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("account.id", ondelete="RESTRICT"), index=True
    )
    system_code: Mapped[str | None] = mapped_column(String(10))
    currency: Mapped[str] = mapped_column(String(3))
    # Integer minor units (ADR-0004): positive = debit, negative = credit.
    amount_minor: Mapped[int]
