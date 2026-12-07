"""Flags API. Amounts are decimal strings in each account's currency."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from fullscope.auth.routes import require_session
from fullscope.balances.core import format_amount
from fullscope.db import get_db
from fullscope.flags import service
from fullscope.flags.core import Flag
from fullscope.money.currencies import MINOR_UNITS

router = APIRouter(prefix="/api/flags", tags=["flags"], dependencies=[Depends(require_session)])
Db = Annotated[Session, Depends(get_db)]


class FlagOut(BaseModel):
    model_config = ConfigDict(serialize_by_alias=True)

    account_id: int
    currency: str
    start: date = Field(serialization_alias="from")  # the day after the earlier balance
    end: date = Field(serialization_alias="to")  # the later balance's day
    amount: str  # what the entries miss: an adjustment of this amount settles it
    before: str  # the earlier balance
    after: str  # the later balance


def flag_out(flag: Flag, currency: str) -> FlagOut:
    units = MINOR_UNITS[currency]
    return FlagOut(
        account_id=flag.account_id,
        currency=currency,
        start=flag.start,
        end=flag.end,
        amount=format_amount(flag.amount_minor, units),
        before=format_amount(flag.before_minor, units),
        after=format_amount(flag.after_minor, units),
    )


@router.get("")
def list_flags(db: Db, account_id: int | None = None) -> list[FlagOut]:
    """Open flags, oldest first; worked out on each request (ADR-0015)."""
    return [flag_out(flag, currency) for flag, currency in service.open_flags(db, account_id)]


wallet_router = APIRouter(
    prefix="/api/cash-spending", tags=["flags"], dependencies=[Depends(require_session)]
)


@wallet_router.get("")
def list_cash_spending(db: Db, account_id: int | None = None) -> list[FlagOut]:
    """Each wallet's spending between two counts, oldest first (#160, ADR-0017).

    Same fields as a flag; `amount` is what was spent, negative for a surplus.
    """
    return [flag_out(flag, currency) for flag, currency in service.wallet_spending(db, account_id)]


vehicle_router = APIRouter(
    prefix="/api/depreciation", tags=["flags"], dependencies=[Depends(require_session)]
)


@vehicle_router.get("")
def list_depreciation(db: Db, account_id: int | None = None) -> list[FlagOut]:
    """Each vehicle's fall in value between two values, oldest first (#165, ADR-0022).

    Same fields as a flag; `amount` is the fall, negative for a rise.
    """
    return [
        flag_out(flag, currency) for flag, currency in service.vehicle_depreciation(db, account_id)
    ]
