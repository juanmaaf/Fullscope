"""The entry and posting tables (ADR-0015)."""

from datetime import date, datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from fullscope.db import Base


class Entry(Base):
    __tablename__ = "entry"

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date]
    template: Mapped[str] = mapped_column(String(30))  # one of entries.core.Template
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The later half of an own transfer in transit links to the earlier half (#138): deleting
    # the earlier half deletes this one; entries.service deletes the other way round.
    transit_of_id: Mapped[int | None] = mapped_column(
        ForeignKey("entry.id", ondelete="CASCADE"), index=True
    )
    postings: Mapped[list[Posting]] = relationship(cascade="all, delete-orphan")


# SQLite counts a true comparison as 1.
ONE_TARGET = "(account_id IS NOT NULL) + (system_code IS NOT NULL) + (category_id IS NOT NULL) = 1"
# A 133 posting names its fund, and no other posting does (ADR-0018).
FUND_ON_133 = (
    "(fund_account_id IS NOT NULL) = (system_code IS NOT NULL AND system_code = '133')"
)


class Posting(Base):
    """Posts to exactly one of: a user's account, a system account, a category."""

    __tablename__ = "posting"
    # Named: Alembic's batch mode on SQLite drops unnamed CHECK constraints.
    __table_args__ = (
        CheckConstraint(ONE_TARGET, name="ck_posting_one_target"),
        CheckConstraint(FUND_ON_133, name="ck_posting_fund_on_133"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # The database deletes an entry's postings with it.
    entry_id: Mapped[int] = mapped_column(ForeignKey("entry.id", ondelete="CASCADE"), index=True)
    # An account with postings can't be deleted.
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("account.id", ondelete="RESTRICT"), index=True
    )
    system_code: Mapped[str | None] = mapped_column(String(10))
    # A category with postings can't be deleted: merging is the way out (ADR-0016).
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("category.id", ondelete="RESTRICT"), index=True
    )
    # The fund whose 133 sub-account this is; a fund with one can't be deleted.
    fund_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("account.id", ondelete="RESTRICT"), index=True
    )
    currency: Mapped[str] = mapped_column(String(3))
    # Integer minor units (ADR-0004): positive = debit, negative = credit.
    amount_minor: Mapped[int]
