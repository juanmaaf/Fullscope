"""Upload a bank file into a batch of staged rows; list and show batches (ADR-0019).

The file is parsed in memory and never stored.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from fullscope.accounts.models import Account
from fullscope.balances.models import Balance
from fullscope.entries import service as entries
from fullscope.entries.core import AccountRef, Template, check_form
from fullscope.imports.caixabank import CAIXABANK
from fullscope.imports.core import (
    InvalidImport,
    StagedRow,
    closing_balance,
    days_that_miss,
    form_for,
    row_hashes,
    to_minor,
)
from fullscope.imports.models import ImportBatch, ImportRow
from fullscope.imports.read import read
from fullscope.journal.core import InvalidEntry
from fullscope.journal.models import Entry
from fullscope.money.currencies import MINOR_UNITS

SOURCES = {"caixabank": CAIXABANK}


class NotFound(Exception):
    pass


@dataclass(frozen=True)
class Upload:
    batch: ImportBatch | None  # None when the file has nothing new
    new: int
    already_imported: int
    conflicts: int


def _account(db: Session, account_id: int) -> Account:
    account = db.get(Account, account_id)
    if account is None:
        raise NotFound("No such account.")
    return account


def _staged(data: bytes, source: str, currency: str) -> list[StagedRow]:
    """The file's rows in the account's minor units. Raises InvalidFile or InvalidImport."""
    statement = read(data, SOURCES[source])
    if statement.currency != currency:
        if statement.currency not in MINOR_UNITS:
            raise InvalidImport("The file's currency isn't a known currency code.")
        raise InvalidImport(f"The file is in {statement.currency}, the account in {currency}.")
    units = MINOR_UNITS[currency]
    return [
        StagedRow(
            row.date,
            row.value_date,
            row.label,
            row.extra,
            to_minor(row.amount, units),
            to_minor(row.balance, units),
        )
        for row in statement.rows
    ]


def upload(db: Session, account_id: int, source: str, data: bytes) -> Upload:
    account = _account(db, account_id)
    rows = _staged(data, source, account.currency)
    hashes = row_hashes(account_id, rows)
    known = set(db.scalars(select(ImportRow.hash).where(ImportRow.hash.in_(hashes))))
    new = [(row, digest) for row, digest in zip(rows, hashes, strict=True) if digest not in known]
    if not new:
        return Upload(None, 0, len(rows), 0)

    # Near matches: earlier rows of this account with the same date, amount and label, that
    # this file doesn't already match exactly (a second identical purchase is no conflict).
    earlier = db.scalars(
        select(ImportRow)
        .join(ImportBatch)
        .where(
            ImportBatch.account_id == account_id,
            ImportRow.date.between(rows[0].date, rows[-1].date),
            ImportRow.hash.not_in(known),
        )
        .order_by(ImportRow.id)
    )
    near: dict[tuple[object, ...], int] = {}
    for row in earlier:
        near.setdefault((row.date, row.amount_minor, row.label), row.id)

    batch = ImportBatch(
        account_id=account_id,
        source=source,
        first_date=rows[0].date,
        last_date=rows[-1].date,
        balance_misses=[day.isoformat() for day in days_that_miss(rows)],
        closing_balance_minor=closing_balance(rows),
        created_at=datetime.now(UTC),
    )
    for position, (row, digest) in enumerate(new):
        batch.rows.append(
            ImportRow(
                position=position,
                date=row.date,
                value_date=row.value_date,
                label=row.label,
                extra=row.extra,
                amount_minor=row.amount_minor,
                balance_minor=row.balance_minor,
                hash=digest,
                conflict_with_id=near.get((row.date, row.amount_minor, row.label)),
            )
        )
    db.add(batch)
    db.commit()
    conflicts = sum(row.conflict_with_id is not None for row in batch.rows)
    return Upload(batch, len(new), len(rows) - len(new), conflicts)


def currency_of(db: Session, batch: ImportBatch) -> str:
    return _account(db, batch.account_id).currency


def list_batches(db: Session) -> list[ImportBatch]:
    return list(db.scalars(select(ImportBatch).order_by(ImportBatch.id.desc())))


def get_batch(db: Session, batch_id: int) -> ImportBatch:
    batch = db.get(ImportBatch, batch_id)
    if batch is None:
        raise NotFound("No such import.")
    return batch


# Review and confirm (#135)


@dataclass(frozen=True)
class Choice:
    """What the user picked for a staged row."""

    row_id: int
    template: Template
    category_id: int | None = None
    to_account_id: int | None = None


class BalanceConflict(Exception):
    """A different balance is already recorded on the import's last date."""

    def __init__(self, yours_minor: int, file_minor: int) -> None:
        super().__init__("A different balance is already recorded on that date.")
        self.yours_minor, self.file_minor = yours_minor, file_minor


def _ref(db: Session, account_id: int) -> AccountRef:
    return AccountRef(account_id, _account(db, account_id).currency)


def _rows(batch: ImportBatch, row_ids: Sequence[int]) -> list[ImportRow]:
    by_id = {row.id: row for row in batch.rows}
    if len(set(row_ids)) != len(row_ids):
        raise InvalidImport("A row is listed twice.")
    missing = next((row_id for row_id in row_ids if row_id not in by_id), None)
    if missing is not None:
        raise InvalidImport(f"Row {missing} is not in this import.")
    return [by_id[row_id] for row_id in row_ids]


def _open(row: ImportRow) -> None:
    if row.entry_id is not None or row.skipped:
        raise InvalidImport(f"Row {row.id} is already confirmed or skipped.")


def confirm(db: Session, batch_id: int, choices: Sequence[Choice]) -> ImportBatch:
    """Each chosen row becomes an entry on its operation date.

    All or none: on an error nothing is committed, and the request's session rolls back.
    """
    batch = get_batch(db, batch_id)
    account = _ref(db, batch.account_id)
    rows = _rows(batch, [choice.row_id for choice in choices])
    for row, choice in zip(rows, choices, strict=True):
        _open(row)
        try:
            to = None if choice.to_account_id is None else _ref(db, choice.to_account_id)
            form = form_for(row.amount_minor, account, choice.template, choice.category_id, to)
            check_form(form)
            entries.check_category(db, form)
            entry = entries.add_entry(db, form, row.date)
        except (InvalidImport, InvalidEntry, NotFound) as e:
            raise InvalidImport(f"Row {row.id}: {e}") from e
        db.flush()  # gives the entry its id
        row.entry_id = entry.id
    db.commit()
    return batch


def skip(db: Session, batch_id: int, row_ids: Sequence[int], skipped: bool) -> ImportBatch:
    """Skip rows that shouldn't become entries, or bring them back."""
    batch = get_batch(db, batch_id)
    for row in _rows(batch, row_ids):
        if row.entry_id is not None:
            raise InvalidImport(f"Row {row.id} is already confirmed.")
        row.skipped = skipped
    db.commit()
    return batch


def record_closing_balance(db: Session, batch_id: int, replace: bool) -> Balance:
    """The file's last balance becomes the account's balance on the import's last date."""
    batch = get_batch(db, batch_id)
    closing = batch.closing_balance_minor
    if closing is None:
        raise InvalidImport(
            "This file's closing balance isn't clear from its last day: enter it by hand."
        )
    on = batch.last_date
    balance = db.scalar(
        select(Balance).where(Balance.account_id == batch.account_id, Balance.date == on)
    )
    if balance is None:
        balance = Balance(
            account_id=batch.account_id, date=on, amount_minor=closing, created_at=datetime.now(UTC)
        )
        db.add(balance)
        db.flush()
        batch.balance_id = balance.id
    elif balance.amount_minor != closing:
        if not replace:
            raise BalanceConflict(balance.amount_minor, closing)
        balance.amount_minor = closing
        # Created by another import: now this one's, so undoing that one keeps it.
        owner = db.scalar(select(ImportBatch).where(ImportBatch.balance_id == balance.id))
        if owner is not None:
            owner.balance_id = None
            batch.balance_id = balance.id
    db.commit()
    return balance


def undo(db: Session, batch_id: int) -> None:
    """Delete the batch with its entries and the balance record it created."""
    batch = get_batch(db, batch_id)
    for row in batch.rows:
        if row.entry_id is not None:
            db.delete(db.get_one(Entry, row.entry_id))
    if batch.balance_id is not None:
        db.delete(db.get_one(Balance, batch.balance_id))
    db.delete(batch)
    db.commit()


def bank_text(db: Session, entry_id: int) -> tuple[str, str] | None:
    """The bank's label and extra text of an entry confirmed from an import."""
    row = db.scalar(select(ImportRow).where(ImportRow.entry_id == entry_id))
    return None if row is None else (row.label, row.extra)
