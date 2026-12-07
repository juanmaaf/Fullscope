"""Budgets API (ADR-0023). Amounts are decimal strings, never JSON numbers."""

from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from fullscope.auth.routes import require_session
from fullscope.balances.core import format_amount
from fullscope.budgets import core, service
from fullscope.budgets.models import BudgetLimit
from fullscope.db import get_db
from fullscope.money.currencies import MINOR_UNITS
from fullscope.statement.routes import MissingRate, Month, RowOut, first_day, row_out
from fullscope.statement.service import NoBaseCurrency

router = APIRouter(prefix="/api/budgets", tags=["budgets"], dependencies=[Depends(require_session)])
Db = Annotated[Session, Depends(get_db)]


class LimitOut(BaseModel):
    category_id: int | None  # set: an expense category
    line: str | None  # set: a PGC 6 parent code, or 629.EF
    month: str  # YYYY-MM: from this month on
    amount: str | None  # null: removed from this month on; in the base currency


class BarOut(BaseModel):
    category_id: int | None
    line: str | None
    limit: str
    spent: str  # net of refunds
    over: str  # spent past the limit, "0.00" within it
    left: str  # the limit not yet spent, "0.00" past it
    pace: str | None  # the current month only: the day's share of the limit
    rows: list[RowOut]  # behind spent, as in the income statement


class BudgetsOut(BaseModel):
    month: str  # YYYY-MM
    currency: str  # the base currency: every amount is in it
    bars: list[BarOut]
    missing: list[MissingRate]  # amounts left out of spent for want of a rate


class LimitIn(BaseModel):
    category_id: int | None = None
    line: str | None = None
    month: str = Field(pattern=r"^[1-9]\d{3}-(0[1-9]|1[0-2])$")  # from this month on
    amount: str | None  # null removes the limit from `month` on


def _money(minor: int, currency: str) -> str:
    return format_amount(minor, MINOR_UNITS[currency])


def _limit(limit: BudgetLimit, base: str) -> LimitOut:
    amount = limit.amount_minor
    return LimitOut(
        category_id=limit.category_id,
        line=limit.line,
        month=limit.month.strftime("%Y-%m"),
        amount=None if amount is None else _money(amount, base),
    )


def _bar(bar: core.Bar, base: str) -> BarOut:
    return BarOut(
        category_id=bar.target.category_id,
        line=bar.target.line,
        limit=_money(bar.limit_minor, base),
        spent=_money(bar.spent_minor, base),
        over=_money(bar.over_minor, base),
        left=_money(bar.left_minor, base),
        pace=None if bar.pace_minor is None else _money(bar.pace_minor, base),
        rows=[row_out(row, base) for row in bar.rows],
    )


@router.get("")
def month_budgets(db: Db, month: Month, today: date | None = None) -> BudgetsOut:
    """Each limit in force in `month`, spent against it. `today`: the browser's date."""
    try:
        statement, bars = service.month_bars(
            db, first_day(month), today or datetime.now(UTC).date()
        )
    except NoBaseCurrency as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    base = statement.base
    return BudgetsOut(
        month=month,
        currency=base,
        bars=[_bar(bar, base) for bar in bars],
        missing=[MissingRate(currency=c, date=d) for c, d in statement.missing],
    )


@router.get("/limits")
def list_limits(db: Db) -> list[LimitOut]:
    """Every limit and removal, by target, then month. None before a base currency is set."""
    try:
        base = service.base(db)
    except NoBaseCurrency:
        return []
    return [_limit(limit, base) for limit in service.list_limits(db)]


@router.put("/limits")
def set_limit(form: LimitIn, db: Db) -> LimitOut:
    """Set, change or remove a limit from a month on, in the base currency."""
    target = core.Target(form.category_id, form.line)
    try:
        limit = service.set_limit(db, target, first_day(form.month), form.amount)
    except NoBaseCurrency as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except service.InvalidLimit as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return _limit(limit, service.base(db))
