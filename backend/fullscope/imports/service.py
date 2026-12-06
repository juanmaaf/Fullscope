"""Upload a bank file into a batch of staged rows; list and show batches (ADR-0019).

The file is parsed in memory and never stored.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from fullscope.accounts.models import Account
from fullscope.imports.caixabank import CAIXABANK
from fullscope.imports.core import (
    InvalidImport,
    StagedRow,
    days_that_miss,
    row_hashes,
    to_minor,
)
from fullscope.imports.models import ImportBatch, ImportRow
from fullscope.imports.read import read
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
