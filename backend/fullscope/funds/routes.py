"""Funds API (ADR-0018). Amounts are decimal strings: each fund's in its own currency, `base` and
the totals in the base currency."""

from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from fullscope.accounts.core import AccountType
from fullscope.auth.routes import require_session
from fullscope.balances.core import format_amount
from fullscope.db import get_db
from fullscope.funds import service
from fullscope.funds.core import Position
from fullscope.money.currencies import MINOR_UNITS

router = APIRouter(prefix="/api/funds", tags=["funds"], dependencies=[Depends(require_session)])
Db = Annotated[Session, Depends(get_db)]


class FiguresOut(BaseModel):
    value: str
    cost: str
    gain: str  # unrealised: value - cost


class TotalsOut(FiguresOut):
    currency: str
    incomplete: list[str]  # currencies with no rate on or before the date: left out


class FundOut(FiguresOut):
    account_id: int
    name: str
    type: AccountType
    currency: str
    value_date: date | None  # the value's date; None: entries only, no value yet
    entries: list[int]  # the entries behind the cost, oldest first
    entries_since: int  # the entries added to the value after its date
    rate: str | None  # None: same currency as the base, no rate or no base currency
    rate_date: date | None
    base: FiguresOut | None  # None: no rate, or no base currency


class FundsOut(BaseModel):
    funds: list[FundOut]
    totals: TotalsOut | None  # None before the base currency is chosen


def _figures(position: Position, currency: str) -> FiguresOut:
    units = MINOR_UNITS[currency]
    return FiguresOut(
        value=format_amount(position.value_minor, units),
        cost=format_amount(position.cost_minor, units),
        gain=format_amount(position.gain_minor, units),
    )


def _fund(fund: service.Fund, base: str | None) -> FundOut:
    converted = fund.converted
    in_base = converted.position if converted else None
    return FundOut(
        **_figures(fund.position, fund.account.currency).model_dump(),
        account_id=fund.account.id,
        name=fund.account.name,
        type=AccountType(fund.account.type),
        currency=fund.account.currency,
        value_date=fund.value_date,
        entries=fund.entry_ids,
        entries_since=fund.entries_since,
        rate=converted.rate if converted else None,
        rate_date=converted.rate_date if converted else None,
        base=_figures(in_base, base) if in_base and base else None,
    )


@router.get("")
def funds(db: Db, on: date | None = None) -> FundsOut:
    # The browser passes its own date; this default is UTC.
    found, totals = service.funds_on(db, on or datetime.now(UTC).date())
    return FundsOut(
        funds=[_fund(fund, totals.base if totals else None) for fund in found],
        totals=None
        if totals is None
        else TotalsOut(
            **_figures(totals.position, totals.base).model_dump(),
            currency=totals.base,
            incomplete=totals.incomplete,
        ),
    )
