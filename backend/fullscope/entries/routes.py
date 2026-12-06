"""Entries API. Amounts are decimal strings in each account's currency."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from fullscope.auth.routes import require_session
from fullscope.balances.core import format_amount
from fullscope.db import get_db
from fullscope.entries import service
from fullscope.entries.core import Template
from fullscope.journal.core import InvalidEntry
from fullscope.journal.models import Entry
from fullscope.money.currencies import MINOR_UNITS

router = APIRouter(prefix="/api/entries", tags=["entries"], dependencies=[Depends(require_session)])
Db = Annotated[Session, Depends(get_db)]


class EntryIn(BaseModel):
    template: Template
    date: date
    note: str | None = None
    account_id: int  # a transfer's "from"
    amount: str
    category_id: int | None = None
    to_account_id: int | None = None
    to_amount: str | None = None  # a transfer across currencies


class PostingOut(BaseModel):
    account_id: int | None
    system_code: str | None
    category_id: int | None
    currency: str
    amount: str  # positive = debit


class EntryOut(BaseModel):
    id: int
    template: Template
    date: date
    note: str | None
    account_id: int
    amount: str
    category_id: int | None
    to_account_id: int | None
    to_amount: str | None
    postings: list[PostingOut]


def _money(minor: int, currency: str) -> str:
    return format_amount(minor, MINOR_UNITS[currency])


def _out(entry: Entry) -> EntryOut:
    form = service.form_of_entry(entry)
    to = form.to_account
    return EntryOut(
        id=entry.id,
        template=form.template,
        date=entry.date,
        note=entry.note,
        account_id=form.account.id,
        amount=_money(form.amount_minor, form.account.currency),
        category_id=form.category_id,
        to_account_id=None if to is None else to.id,
        to_amount=None
        if to is None or form.to_amount_minor is None
        else _money(form.to_amount_minor, to.currency),
        postings=[
            PostingOut(
                account_id=p.account_id,
                system_code=p.system_code,
                category_id=p.category_id,
                currency=p.currency,
                amount=_money(p.amount_minor, p.currency),
            )
            for p in entry.postings
        ],
    )


def _draft(form: EntryIn) -> service.Draft:
    return service.Draft(
        template=form.template,
        date=form.date,
        note=form.note,
        account_id=form.account_id,
        amount=form.amount,
        category_id=form.category_id,
        to_account_id=form.to_account_id,
        to_amount=form.to_amount,
    )


@router.post("", status_code=201)
def create_entry(form: EntryIn, db: Db) -> EntryOut:
    try:
        return _out(service.create_entry(db, _draft(form)))
    except InvalidEntry as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.get("/{entry_id}")
def get_entry(entry_id: int, db: Db) -> EntryOut:
    try:
        return _out(service.get_entry(db, entry_id))
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail="No such entry.") from e


@router.put("/{entry_id}")
def replace_entry(entry_id: int, form: EntryIn, db: Db) -> EntryOut:
    try:
        return _out(service.replace_entry(db, entry_id, _draft(form)))
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail="No such entry.") from e
    except InvalidEntry as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.delete("/{entry_id}", status_code=204)
def delete_entry(entry_id: int, db: Db) -> None:
    try:
        service.delete_entry(db, entry_id)
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail="No such entry.") from e
