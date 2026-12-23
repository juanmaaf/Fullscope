"""Import batches and their staged rows (ADR-0019, ADR-0025). Rows become entries in #135."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from fullscope.db import Base


class ImportBatch(Base):
    __tablename__ = "import_batch"

    id: Mapped[int] = mapped_column(primary_key=True)
    # The database deletes an account's batches with it.
    account_id: Mapped[int] = mapped_column(
        ForeignKey("account.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[str] = mapped_column(String(30))  # a key of service.SOURCES, or FUND_SOURCE
    first_date: Mapped[date]  # the file's period, all rows included
    last_date: Mapped[date]
    # ISO dates whose movements miss the file's running balance. Checked on the whole file
    # at upload: the rows already imported aren't stored again, so they can't be rechecked.
    balance_misses: Mapped[list[str]] = mapped_column(JSON)
    # The file's closing balance (core.closing_balance), in minor units; None when its last
    # day doesn't tell a single one, or for batches from before #135.
    closing_balance_minor: Mapped[int | None]
    # The balance record this batch created, or took over from another import by replacing
    # it; undo removes it. A balance the user had entered stays theirs, even if replaced.
    balance_id: Mapped[int | None] = mapped_column(ForeignKey("balance.id", ondelete="SET NULL"))
    # Days before the last whose recorded balance differs from the file's single closing (#180):
    # {"date": ISO, "recorded_minor", "file_minor", "status": "open" | "accepted" | "declined"}.
    # An accepted one keeps the recorded amount, so undo can put it back.
    balance_offers: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    rows: Mapped[list[ImportRow]] = relationship(
        cascade="all, delete-orphan", order_by="ImportRow.position"
    )
    # A fund operations file's rows; such a batch has no `rows`.
    fund_rows: Mapped[list[StagedFundRow]] = relationship(
        cascade="all, delete-orphan", order_by="StagedFundRow.position"
    )


class ImportRow(Base):
    __tablename__ = "import_row"

    id: Mapped[int] = mapped_column(primary_key=True)
    # The database deletes a batch's rows with it.
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("import_batch.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]  # in the file, oldest first
    date: Mapped[date]
    value_date: Mapped[date]
    # The bank's text, masked (#133); never changed after the upload.
    label: Mapped[str] = mapped_column(Text)
    extra: Mapped[str] = mapped_column(Text)
    # Integer minor units of the account's currency (ADR-0004).
    amount_minor: Mapped[int]
    balance_minor: Mapped[int]
    hash: Mapped[str] = mapped_column(String(64), unique=True)  # core.row_hashes
    # An earlier imported row with the same date, amount and label: the user decides (#135).
    conflict_with_id: Mapped[int | None] = mapped_column(
        ForeignKey("import_row.id", ondelete="SET NULL")
    )
    # The entry confirmed from this row; deleting the entry returns the row to staged.
    # The entry keeps the bank's text through this link.
    entry_id: Mapped[int | None] = mapped_column(
        ForeignKey("entry.id", ondelete="SET NULL"), index=True
    )
    # True when the row was linked to an entry it didn't create: the other leg of an own
    # transfer, or an entry made by hand (#137). Undo deletes only entries a row created.
    linked: Mapped[bool] = mapped_column(default=False)
    skipped: Mapped[bool] = mapped_column(default=False)  # not imported, kept so it won't return


class StagedFundRow(Base):
    """A row of a fund operations file (ADR-0025): its columns, unchanged after the upload."""

    __tablename__ = "fund_row"

    id: Mapped[int] = mapped_column(primary_key=True)
    # The database deletes a batch's rows with it.
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("import_batch.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]  # in the file, which has no date order
    operation_date: Mapped[date]
    settlement_date: Mapped[date]
    order_number: Mapped[str] = mapped_column(String(12), unique=True)  # the row's identity
    market: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)  # the operation type, as the file writes it
    isin: Mapped[str] = mapped_column(String(12))
    fund: Mapped[str] = mapped_column(Text)
    # Exact text, never in a calculation (ADR-0018).
    units: Mapped[str] = mapped_column(String(30))
    price: Mapped[str] = mapped_column(String(30))
    # The batch account's currency, in integer minor units (ADR-0004); always positive.
    amount_minor: Mapped[int]
    skipped: Mapped[bool] = mapped_column(default=False)
    links: Mapped[list[FundRowEntry]] = relationship(
        cascade="all, delete-orphan", order_by="FundRowEntry.entry_id"
    )

    @property
    def to_review(self) -> bool:
        return not self.links and not self.skipped


class FundRowEntry(Base):
    """An entry a fund row created or was linked to: one sale can have several."""

    __tablename__ = "fund_row_entry"

    fund_row_id: Mapped[int] = mapped_column(
        ForeignKey("fund_row.id", ondelete="CASCADE"), primary_key=True
    )
    # Deleting the entry returns the row to staged.
    entry_id: Mapped[int] = mapped_column(
        ForeignKey("entry.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    linked: Mapped[bool] = mapped_column(default=False)  # as ImportRow.linked
