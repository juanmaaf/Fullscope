"""Net worth API. Amounts are decimal strings in the base currency."""

from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from fullscope.accounts.core import AccountType, Kind
from fullscope.auth.routes import require_session
from fullscope.balances.core import format_amount
from fullscope.db import get_db
from fullscope.money.currencies import MINOR_UNITS
from fullscope.networth import core, service

router = APIRouter(
    prefix="/api/net-worth", tags=["net worth"], dependencies=[Depends(require_session)]
)
allocation_router = APIRouter(
    prefix="/api/allocation", tags=["net worth"], dependencies=[Depends(require_session)]
)
Db = Annotated[Session, Depends(get_db)]


class LineOut(BaseModel):
    account_id: int | None  # None: money in transit (#138)
    name: str | None  # None for money in transit: the frontend names it
    kind: Kind
    currency: str
    balance_date: date | None  # None: no balance yet, postings only
    balance: str | None  # in the account's currency
    postings: str  # the postings after the balance, as they change the amount
    postings_count: int
    rate: str | None
    rate_date: date | None
    value: str | None  # in the base currency; None when the rate is missing


class NetWorthOut(BaseModel):
    date: date
    currency: str
    net_worth: str
    assets: str
    liabilities: str
    incomplete: list[str]
    lines: list[LineOut]


class GroupOut(BaseModel):
    type: AccountType
    value: str
    share: str | None  # percent of its side, 1 decimal
    accounts: list[str | None]  # the accounts summed; None: money in transit


class AllocationOut(BaseModel):
    date: date
    currency: str
    incomplete: list[str]
    assets: list[GroupOut]
    liabilities: list[GroupOut]


class PointOut(BaseModel):
    date: date
    net_worth: str
    incomplete: bool
    started: list[str]  # names of the accounts whose first record is this date (#205)


def _today() -> date:
    # The browser passes its own date; this default is UTC.
    return datetime.now(UTC).date()


def _money(minor: int, currency: str) -> str:
    return format_amount(minor, MINOR_UNITS[currency])


def _out(result: core.NetWorth) -> NetWorthOut:
    base = result.base
    return NetWorthOut(
        date=result.on,
        currency=base,
        net_worth=_money(result.net_minor, base),
        assets=_money(result.assets_minor, base),
        liabilities=_money(result.liabilities_minor, base),
        incomplete=result.incomplete,
        lines=[
            LineOut(
                account_id=line.account_id,
                name=line.name,
                kind=line.kind,
                currency=line.currency,
                balance_date=line.balance_date,
                balance=None
                if line.balance_minor is None
                else _money(line.balance_minor, line.currency),
                postings=_money(line.postings_minor, line.currency),
                postings_count=line.postings_count,
                rate=line.rate,
                rate_date=line.rate_date,
                value=None if line.value_minor is None else _money(line.value_minor, base),
            )
            for line in result.lines
        ],
    )


@router.get("")
def net_worth(db: Db, on: date | None = None) -> NetWorthOut:
    try:
        return _out(service.on_date(db, on or _today()))
    except service.NoBaseCurrency as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@router.get("/history")
def history(db: Db, until: date | None = None) -> list[PointOut]:
    try:
        points = service.over_time(db, until or _today())
    except service.NoBaseCurrency as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    return [
        PointOut(
            date=p.on,
            net_worth=_money(p.net_minor, p.base),
            incomplete=bool(p.incomplete),
            started=p.started,
        )
        for p in points
    ]


@allocation_router.get("")
def allocation(db: Db, on: date | None = None) -> AllocationOut:
    try:
        result = service.allocation_on(db, on or _today())
    except service.NoBaseCurrency as e:
        raise HTTPException(status_code=409, detail=str(e)) from e

    def groups(side: list[core.Group]) -> list[GroupOut]:
        return [
            GroupOut(
                type=g.type,
                value=_money(g.value_minor, result.base),
                share=None if g.share is None else str(g.share),
                accounts=g.accounts,
            )
            for g in side
        ]

    return AllocationOut(
        date=result.on,
        currency=result.base,
        incomplete=result.incomplete,
        assets=groups(result.assets),
        liabilities=groups(result.liabilities),
    )
