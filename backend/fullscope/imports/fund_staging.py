"""Stage a fund operations file's rows, identified by their order number (ADR-0025)."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from fullscope.accounts.models import Account
from fullscope.imports.core import to_minor
from fullscope.imports.inversis_funds import FundRow, read_funds
from fullscope.imports.models import StagedFundRow
from fullscope.money.currencies import MINOR_UNITS


def new_rows(
    db: Session, account: Account, data: bytes
) -> tuple[list[FundRow], list[StagedFundRow], list[str]]:
    """The file's rows, those not imported yet, and the order numbers imported before with
    other content. Raises InvalidFile or InvalidImport."""
    rows = read_funds(data, account.currency)
    orders = [row.order_number for row in rows]
    known = {
        row.order_number: row
        for row in db.scalars(select(StagedFundRow).where(StagedFundRow.order_number.in_(orders)))
    }
    new: list[StagedFundRow] = []
    changed: list[str] = []
    for position, row in enumerate(rows):
        staged = StagedFundRow(
            position=position,
            operation_date=row.operation_date,
            settlement_date=row.settlement_date,
            order_number=row.order_number,
            market=row.market,
            kind=row.kind,
            isin=row.isin,
            fund=row.fund,
            units=format(row.units, "f"),  # never 1E-7
            price=format(row.price, "f"),
            amount_minor=to_minor(row.amount, MINOR_UNITS[row.currency]),
        )
        earlier = known.get(row.order_number)
        if earlier is None:
            new.append(staged)
        elif _content(earlier) != _content(staged):
            changed.append(row.order_number)
    return rows, new, changed


def _content(row: StagedFundRow) -> tuple[object, ...]:
    return (
        row.operation_date,
        row.settlement_date,
        row.market,
        row.kind,
        row.isin,
        row.fund,
        Decimal(row.units),  # 24.3 is 24.30
        Decimal(row.price),
        row.amount_minor,
    )
