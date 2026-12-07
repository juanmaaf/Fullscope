"""Income statement API. Amounts are decimal strings; `base_amount` in the base currency."""

import calendar
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from fullscope.auth.routes import require_session
from fullscope.balances.core import format_amount
from fullscope.db import get_db
from fullscope.money.currencies import MINOR_UNITS
from fullscope.statement import core, service

router = APIRouter(
    prefix="/api/statement", tags=["statement"], dependencies=[Depends(require_session)]
)
Db = Annotated[Session, Depends(get_db)]


class RowOut(BaseModel):
    entry_id: int | None  # None: worked out from balances (cash spending, depreciation)
    date: date
    note: str | None
    account_id: int | None
    category_id: int | None
    currency: str
    amount: str  # as shown on its line, in `currency`
    rate: str | None  # None: already in the base currency
    base_amount: str


class LineOut(BaseModel):
    code: str  # the PGC parent, or 7632, 6300, 629.EF, 681
    total: str
    rows: list[RowOut]


class MissingRate(BaseModel):
    currency: str
    date: date


class StatementOut(BaseModel):
    month: str  # YYYY-MM
    currency: str
    income: list[LineOut]
    expenses: list[LineOut]
    total_income: str
    total_expenses: str
    result: str  # income - expenses
    missing: list[MissingRate]  # amounts left out for want of a rate


def _money(minor: int, currency: str) -> str:
    return format_amount(minor, MINOR_UNITS[currency])


def row_out(r: core.Row, base: str) -> RowOut:
    return RowOut(
        entry_id=r.item.entry_id,
        date=r.item.date,
        note=r.item.note,
        account_id=r.item.account_id,
        category_id=r.item.category_id,
        currency=r.item.currency,
        amount=_money(r.item.minor, r.item.currency),
        rate=r.rate,
        base_amount=_money(r.base_minor, base),
    )


def _line(line: core.Line, base: str) -> LineOut:
    rows = [row_out(r, base) for r in line.rows]
    return LineOut(code=line.code, total=_money(line.total_minor, base), rows=rows)


Month = Annotated[str, Query(pattern=r"^[1-9]\d{3}-(0[1-9]|1[0-2])$")]  # YYYY-MM


def first_day(month: str) -> date:
    return date(int(month[:4]), int(month[5:]), 1)


@router.get("")
def month_statement(db: Db, month: Month) -> StatementOut:
    """One month's income and expenses by PGC line, each line with the rows behind it."""
    start = first_day(month)
    end = start.replace(day=calendar.monthrange(start.year, start.month)[1])
    try:
        result = service.month(db, start, end)
    except service.NoBaseCurrency as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    base = result.base
    return StatementOut(
        month=month,
        currency=base,
        income=[_line(line, base) for line in result.income],
        expenses=[_line(line, base) for line in result.expenses],
        total_income=_money(result.income_minor, base),
        total_expenses=_money(result.expenses_minor, base),
        result=_money(result.result_minor, base),
        missing=[MissingRate(currency=c, date=d) for c, d in result.missing],
    )
