"""Balances API. Amounts travel as decimal strings, never JSON numbers (no floats)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from fullscope.auth.routes import require_session
from fullscope.balances import service
from fullscope.balances.core import InvalidAmount, format_amount
from fullscope.balances.models import Balance
from fullscope.db import get_db
from fullscope.money.currencies import MINOR_UNITS

router = APIRouter(
    prefix="/api/accounts/{account_id}/balances",
    tags=["balances"],
    dependencies=[Depends(require_session)],
)
Db = Annotated[Session, Depends(get_db)]


class BalanceIn(BaseModel):
    amount: str


class BalanceOut(BaseModel):
    date: date
    amount: str


def _currency(db: Session, account_id: int) -> str:
    try:
        return service.get_account(db, account_id).currency
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


def _out(balance: Balance, currency: str) -> BalanceOut:
    amount = format_amount(balance.amount_minor, MINOR_UNITS[currency])
    return BalanceOut(date=balance.date, amount=amount)


@router.get("")
def list_balances(account_id: int, db: Db) -> list[BalanceOut]:
    currency = _currency(db, account_id)
    return [_out(b, currency) for b in service.list_balances(db, account_id)]


@router.put("/{on}")
def record_balance(
    account_id: int, on: date, form: BalanceIn, db: Db, confirm_closed: bool = False
) -> BalanceOut:
    currency = _currency(db, account_id)
    try:
        return _out(
            service.record_balance(db, account_id, on, form.amount, confirm_closed), currency
        )
    except InvalidAmount as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.delete("/{on}", status_code=204)
def delete_balance(account_id: int, on: date, db: Db, confirm_closed: bool = False) -> None:
    _currency(db, account_id)
    try:
        service.delete_balance(db, account_id, on, confirm_closed)
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
