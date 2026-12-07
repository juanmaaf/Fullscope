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


@router.get("")
def list_flags(db: Db, account_id: int | None = None) -> list[FlagOut]:
    """Open flags, oldest first; worked out on each request (ADR-0015)."""
    out: list[FlagOut] = []
    for flag, currency in service.open_flags(db, account_id):
        units = MINOR_UNITS[currency]
        out.append(
            FlagOut(
                account_id=flag.account_id,
                currency=currency,
                start=flag.start,
                end=flag.end,
                amount=format_amount(flag.amount_minor, units),
                before=format_amount(flag.before_minor, units),
                after=format_amount(flag.after_minor, units),
            )
        )
    return out
