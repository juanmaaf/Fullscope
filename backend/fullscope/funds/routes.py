"""Funds API (ADR-0018). Amounts are decimal strings in each fund's currency."""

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
from fullscope.money.currencies import MINOR_UNITS

router = APIRouter(prefix="/api/funds", tags=["funds"], dependencies=[Depends(require_session)])
Db = Annotated[Session, Depends(get_db)]


class FundOut(BaseModel):
    account_id: int
    name: str
    type: AccountType
    currency: str
    value: str
    cost: str
    gain: str  # unrealised: value - cost
    value_date: date | None  # the value's date; None: entries only, no value yet
    entries: list[int]  # the entries behind the cost, oldest first


@router.get("")
def funds(db: Db, on: date | None = None) -> list[FundOut]:
    # The browser passes its own date; this default is UTC.
    found = service.funds_on(db, on or datetime.now(UTC).date())
    out: list[FundOut] = []
    for fund in found:
        units = MINOR_UNITS[fund.account.currency]
        out.append(
            FundOut(
                account_id=fund.account.id,
                name=fund.account.name,
                type=AccountType(fund.account.type),
                currency=fund.account.currency,
                value=format_amount(fund.position.value_minor, units),
                cost=format_amount(fund.position.cost_minor, units),
                gain=format_amount(fund.position.gain_minor, units),
                value_date=fund.value_date,
                entries=fund.entry_ids,
            )
        )
    return out
