"""Entries API. Amounts are decimal strings in each account's currency."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from fullscope.auth.routes import require_session
from fullscope.balances.core import format_amount
from fullscope.db import get_db
from fullscope.entries import service
from fullscope.entries.core import Form, Template
from fullscope.imports import service as imports
from fullscope.journal.core import InvalidEntry
from fullscope.journal.models import Entry, Posting
from fullscope.money.currencies import MINOR_UNITS

router = APIRouter(prefix="/api/entries", tags=["entries"], dependencies=[Depends(require_session)])
Db = Annotated[Session, Depends(get_db)]


class PersonShareIn(BaseModel):
    account_id: int  # a person's account
    amount: str | None = None  # None in an even split


class SplitIn(BaseModel):
    """A split's shares (ADR-0024). Even: computed; I'm in it when there's a category."""

    people: list[PersonShareIn]
    my_share: str | None = None  # 0 allowed; None in an even split
    even: bool = False


def split_draft(split: SplitIn | None) -> service.SplitDraft | None:
    if split is None:
        return None
    people = [service.PersonShare(p.account_id, p.amount) for p in split.people]
    return service.SplitDraft(people, split.my_share, split.even)


class EntryIn(BaseModel):
    template: Template
    date: date
    note: str | None = None
    account_id: int  # a transfer's "from"
    # Above 0; an adjustment's is signed: the change to the account's amount (#138).
    amount: str
    category_id: int | None = None  # an adjustment's: None means Unexplained changes (117)
    to_account_id: int | None = None
    to_amount: str | None = None  # a transfer across currencies
    split: SplitIn | None = None  # a split's: `amount` is the total, `category_id` my share's
    # A redemption or switch of the whole holding: removes all the fund's cost (ADR-0018).
    # A set cost's `amount` is the new cost; its row shows the change.
    whole: bool = False


class PersonShareOut(BaseModel):
    account_id: int
    amount: str


class SplitOut(BaseModel):
    people: list[PersonShareOut]
    my_share: str


class PostingOut(BaseModel):
    account_id: int | None
    system_code: str | None
    category_id: int | None
    code: str  # the PGC code shown (ADR-0016)
    name: str | None  # the user's own name; None: the frontend translates it
    currency: str
    amount: str  # positive = debit


class EntryRow(BaseModel):
    """An entry as its form: the journal lists these."""

    id: int
    template: Template
    date: date
    note: str | None
    account_id: int
    amount: str
    category_id: int | None
    to_account_id: int | None
    to_amount: str | None
    split: SplitOut | None  # a split's shares, as entered or computed


class BankText(BaseModel):
    label: str
    extra: str


class EntryOut(EntryRow):
    postings: list[PostingOut]
    # The bank's text of each imported row linked to the entry: two for an own transfer (#137).
    bank_texts: list[BankText]


class EntryPage(BaseModel):
    entries: list[EntryRow]
    more: bool  # older entries remain: ask again with a larger offset


def _money(minor: int, currency: str) -> str:
    return format_amount(minor, MINOR_UNITS[currency])


def _row(db: Session, entry: Entry) -> EntryRow:
    form = service.form_of_entry(entry)
    to = form.to_account
    amount = form.amount_minor
    if form.template == Template.ADJUSTMENT:  # shown as the change to the account (#138)
        amount = service.to_posting(db, form.account.id, amount)
    return EntryRow(
        id=entry.id,
        template=form.template,
        date=entry.date,
        note=entry.note,
        account_id=form.account.id,
        amount=_money(amount, form.account.currency),
        category_id=form.category_id,
        to_account_id=None if to is None else to.id,
        to_amount=None
        if to is None or form.to_amount_minor is None
        else _money(form.to_amount_minor, to.currency),
        split=_split(form),
    )


def _split(form: Form) -> SplitOut | None:
    if form.template != Template.SPLIT:
        return None
    currency = form.account.currency
    return SplitOut(
        people=[
            PersonShareOut(account_id=s.account.id, amount=_money(s.amount_minor, currency))
            for s in form.shares
        ],
        my_share=_money(form.my_share_minor, currency),
    )


def _posting(db: Session, posting: Posting) -> PostingOut:
    code, name = service.code_and_name(db, posting)
    return PostingOut(
        account_id=posting.account_id,
        system_code=posting.system_code,
        category_id=posting.category_id,
        code=code,
        name=name,
        currency=posting.currency,
        amount=_money(posting.amount_minor, posting.currency),
    )


def _out(db: Session, entry: Entry) -> EntryOut:
    postings = [_posting(db, p) for p in entry.postings]
    texts = [
        BankText(label=label, extra=extra) for label, extra in imports.bank_texts(db, entry.id)
    ]
    return EntryOut(**_row(db, entry).model_dump(), postings=postings, bank_texts=texts)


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
        split=split_draft(form.split),
        whole=form.whole,
    )


@router.post("", status_code=201)
def create_entry(form: EntryIn, db: Db, confirm_closed: bool = False) -> EntryOut:
    try:
        return _out(db, service.create_entry(db, _draft(form), confirm_closed))
    except InvalidEntry as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.get("")
def list_entries(
    db: Db,
    account_id: int | None = None,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    template: Template | None = None,
) -> EntryPage:
    """Newest first, a page at a time; `from` and `to` include their own dates.

    `template=adjustment`: the account's latest adjustment comes first (#161).
    """
    entries, more = service.list_entries(db, account_id, start, end, offset, template)
    return EntryPage(entries=[_row(db, e) for e in entries], more=more)


@router.get("/{entry_id}")
def get_entry(entry_id: int, db: Db) -> EntryOut:
    try:
        return _out(db, service.get_entry(db, entry_id))
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail="No such entry.") from e


@router.put("/{entry_id}")
def replace_entry(entry_id: int, form: EntryIn, db: Db, confirm_closed: bool = False) -> EntryOut:
    try:
        return _out(db, service.replace_entry(db, entry_id, _draft(form), confirm_closed))
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail="No such entry.") from e
    except InvalidEntry as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.delete("/{entry_id}", status_code=204)
def delete_entry(entry_id: int, db: Db, confirm_closed: bool = False) -> None:
    try:
        service.delete_entry(db, entry_id, confirm_closed)
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail="No such entry.") from e
