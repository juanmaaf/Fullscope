"""Accounts API. Every route needs a session."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from fullscope.accounts import service
from fullscope.accounts.core import AccountType, Kind, kind_of
from fullscope.accounts.models import Account
from fullscope.auth.routes import require_session
from fullscope.db import get_db

router = APIRouter(
    prefix="/api/accounts", tags=["accounts"], dependencies=[Depends(require_session)]
)
Db = Annotated[Session, Depends(get_db)]


class AccountIn(BaseModel):
    name: str
    type: AccountType
    currency: str


class AccountChange(BaseModel):
    # forbid: a `currency` field is an error, not silently ignored.
    model_config = ConfigDict(extra="forbid")
    name: str | None = None
    type: AccountType | None = None


class AccountOut(BaseModel):
    id: int
    name: str
    type: AccountType
    kind: Kind
    currency: str


def _out(account: Account) -> AccountOut:
    account_type = AccountType(account.type)
    return AccountOut(
        id=account.id,
        name=account.name,
        type=account_type,
        kind=kind_of(account_type),
        currency=account.currency,
    )


def _http_error(e: Exception) -> HTTPException:
    if isinstance(e, service.NotFound):
        return HTTPException(status_code=404, detail="No such account.")
    if isinstance(e, service.DuplicateName):
        return HTTPException(status_code=409, detail=str(e))
    return HTTPException(status_code=422, detail=str(e))


@router.get("")
def list_accounts(db: Db) -> list[AccountOut]:
    return [_out(a) for a in service.list_accounts(db)]


@router.post("", status_code=201)
def create_account(form: AccountIn, db: Db) -> AccountOut:
    try:
        return _out(service.create_account(db, form.name, form.type, form.currency))
    except (service.InvalidAccount, service.DuplicateName) as e:
        raise _http_error(e) from e


@router.patch("/{account_id}")
def update_account(account_id: int, change: AccountChange, db: Db) -> AccountOut:
    try:
        return _out(service.update_account(db, account_id, change.name, change.type))
    except (service.InvalidAccount, service.DuplicateName, service.NotFound) as e:
        raise _http_error(e) from e


@router.delete("/{account_id}", status_code=204)
def delete_account(account_id: int, db: Db) -> None:
    try:
        service.delete_account(db, account_id)
    except service.NotFound as e:
        raise _http_error(e) from e
