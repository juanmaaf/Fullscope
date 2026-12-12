"""Accounts API. Every route needs a session."""

from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from fullscope.accounts import service
from fullscope.accounts.core import AccountType, Kind, kind_of
from fullscope.accounts.models import Account
from fullscope.auth.routes import require_session
from fullscope.balances.core import format_amount
from fullscope.db import get_db
from fullscope.money.currencies import MINOR_UNITS

router = APIRouter(
    prefix="/api/accounts", tags=["accounts"], dependencies=[Depends(require_session)]
)
Db = Annotated[Session, Depends(get_db)]


class AccountIn(BaseModel):
    name: str
    type: AccountType
    currency: str
    isin: str | None = None  # a fund's reference data (ADR-0018), as `units`: a decimal string
    units: str | None = None


class AccountChange(BaseModel):
    # forbid: a `currency` field is an error, not silently ignored.
    model_config = ConfigDict(extra="forbid")
    name: str | None = None
    type: AccountType | None = None
    isin: str | None = None  # blank clears it, as for `units`
    units: str | None = None


class AccountOut(BaseModel):
    id: int
    name: str
    type: AccountType
    kind: Kind
    currency: str
    isin: str | None
    units: str | None


class LatestBalance(BaseModel):
    date: date
    amount: str  # in the account's currency


class ListedAccount(AccountOut):
    # Latest on or before `on`; None without one. A person's: the amount with entries since,
    # dated on its last change.
    latest_balance: LatestBalance | None


def _out(account: Account) -> AccountOut:
    account_type = AccountType(account.type)
    return AccountOut(
        id=account.id,
        name=account.name,
        type=account_type,
        kind=kind_of(account_type),
        currency=account.currency,
        isin=account.isin,
        units=account.units,
    )


def _http_error(e: Exception) -> HTTPException:
    if isinstance(e, service.NotFound):
        return HTTPException(status_code=404, detail="No such account.")
    if isinstance(e, service.DuplicateName | service.HasEntries):
        return HTTPException(status_code=409, detail=str(e))
    return HTTPException(status_code=422, detail=str(e))


@router.get("")
def list_accounts(db: Db, on: date | None = None) -> list[ListedAccount]:
    # The browser passes its own date; the default is UTC, as for net worth.
    on = on or datetime.now(UTC).date()
    # A person's is what they owe now, entries included (ADR-0024): most have no balance.
    latest = service.latest_balances(db, on) | service.person_amounts(db, on)
    listed: list[ListedAccount] = []
    for account in service.list_accounts(db):
        found = latest.get(account.id)
        balance = None
        if found is not None:
            on_date, minor = found
            amount = format_amount(minor, MINOR_UNITS[account.currency])
            balance = LatestBalance(date=on_date, amount=amount)
        listed.append(ListedAccount(**_out(account).model_dump(), latest_balance=balance))
    return listed


@router.post("", status_code=201)
def create_account(form: AccountIn, db: Db) -> AccountOut:
    try:
        return _out(
            service.create_account(db, form.name, form.type, form.currency, form.isin, form.units)
        )
    except (service.InvalidAccount, service.DuplicateName) as e:
        raise _http_error(e) from e


@router.patch("/{account_id}")
def update_account(
    account_id: int, change: AccountChange, db: Db, confirm_closed: bool = False
) -> AccountOut:
    try:
        return _out(
            service.update_account(
                db,
                account_id,
                change.name,
                change.type,
                confirm_closed,
                change.isin,
                change.units,
            )
        )
    except (service.InvalidAccount, service.DuplicateName, service.NotFound) as e:
        raise _http_error(e) from e


@router.delete("/{account_id}", status_code=204)
def delete_account(account_id: int, db: Db, confirm_closed: bool = False) -> None:
    try:
        service.delete_account(db, account_id, confirm_closed)
    except (service.NotFound, service.HasEntries) as e:
        raise _http_error(e) from e
