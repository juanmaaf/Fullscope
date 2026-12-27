"""Imports API. The file is the raw request body, read in memory and never stored.

Amounts travel as decimal strings, never JSON numbers (no floats).
"""

from collections.abc import Callable
from dataclasses import asdict
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from fullscope.auth.routes import require_session
from fullscope.balances.core import format_amount
from fullscope.db import get_db
from fullscope.entries.core import Template
from fullscope.entries.routes import SplitIn, split_draft
from fullscope.imports import service
from fullscope.imports.core import InvalidImport
from fullscope.imports.fund_buys import BuyMatch
from fullscope.imports.inversis_funds import operation_of
from fullscope.imports.match import Leg
from fullscope.imports.models import ImportBatch, ImportRow, StagedFundRow
from fullscope.imports.profile import InvalidFile
from fullscope.imports.suggest import Source, Suggestion, is_bizum
from fullscope.money.currencies import MINOR_UNITS

MAX_FILE_BYTES = 5 * 1024 * 1024

router = APIRouter(tags=["imports"], dependencies=[Depends(require_session)])
Db = Annotated[Session, Depends(get_db)]


async def file_body(request: Request) -> bytes:
    """The request body, refused past MAX_FILE_BYTES without reading the rest."""
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_FILE_BYTES:
            raise HTTPException(status_code=413, detail="The file is larger than 5 MB.")
        chunks.append(chunk)
    return b"".join(chunks)


class BalanceOfferOut(BaseModel):
    """The file's balance on a day where the user recorded another (#180)."""

    date: date
    recorded: str
    file: str
    status: Literal["open", "accepted", "declined"]


class BatchOut(BaseModel):
    id: int
    account_id: int
    currency: str  # the account's: every amount here is in it
    source: str
    first_date: date
    last_date: date
    balance_misses: list[date]
    closing_balance: str | None  # null when the last day doesn't tell one, or before #135
    balance_recorded: bool  # this import created the account's balance on last_date
    balance_offers: list[BalanceOfferOut]  # days before last_date, oldest first
    row_count: int
    to_review: int  # rows neither confirmed nor skipped
    created_at: datetime


class PairOut(BaseModel):
    """A transfer's other leg (#137): an open row of another import, or a transfer entry."""

    row_id: int | None
    entry_id: int | None
    account_id: int
    date: date
    label: str | None  # the bank's text, if known


class SuggestionOut(BaseModel):
    template: Template
    category_id: int | None
    to_account_id: int | None  # a transfer's other account
    source: Source
    rule_id: int | None  # source "rule"
    rule_text: str | None  # source "rule" or "built_in"
    pair: PairOut | None  # source "transfer_match"


class RowOut(BaseModel):
    id: int
    date: date
    value_date: date
    label: str
    extra: str
    amount: str
    balance: str
    conflict_with_id: int | None
    entry_id: int | None  # confirmed
    skipped: bool
    suggestion: SuggestionOut | None  # open rows only (#136)
    bizum: bool  # never suggested: always needs review
    several_pairs: bool  # matches more than one transfer leg: the user chooses (#137)


class BuyOut(BaseModel):
    """What an open buy can be confirmed with (ADR-0026)."""

    accounts: list[int]  # the fund accounts with its ISIN; none: create one, or pick one without
    pair: PairOut | None  # the suggested one of `pairs`
    pairs: list[PairOut]  # open cash rows, or transfers to the fund already recorded
    # The entry a matching cash row made instead, with or without `pairs`: fix it first to
    # confirm the buy alone.
    conflict: PairOut | None


class FundRowOut(BaseModel):
    """A row of a fund operations file, in the file's order (ADR-0025)."""

    id: int
    operation_date: date
    settlement_date: date
    order_number: str
    market: str
    kind: str  # the operation type, as the file writes it
    operation: str | None  # such as "buy"; null for a type that isn't supported
    isin: str
    fund: str
    units: str
    price: str
    amount: str  # always positive
    entry_ids: list[int]
    skipped: bool
    buy: BuyOut | None  # open buys only


class BatchDetail(BatchOut):
    rows: list[RowOut]
    fund_rows: list[FundRowOut]  # only a fund operations import has these, and no `rows`


class UploadOut(BaseModel):
    batch: BatchOut | None  # null when the file has nothing new
    new: int
    already_imported: int
    conflicts: int
    changed: list[str]  # fund order numbers imported before with other content: not staged


def _units(db: Session, batch: ImportBatch) -> int:
    return MINOR_UNITS[service.currency_of(db, batch)]


def _batch(db: Session, batch: ImportBatch) -> BatchOut:
    closing = batch.closing_balance_minor
    currency = service.currency_of(db, batch)
    return BatchOut(
        id=batch.id,
        account_id=batch.account_id,
        currency=currency,
        source=batch.source,
        first_date=batch.first_date,
        last_date=batch.last_date,
        balance_misses=[date.fromisoformat(day) for day in batch.balance_misses],
        closing_balance=None if closing is None else format_amount(closing, MINOR_UNITS[currency]),
        balance_recorded=batch.balance_id is not None,
        balance_offers=[
            BalanceOfferOut(
                date=date.fromisoformat(offer["date"]),
                recorded=format_amount(offer["recorded_minor"], MINOR_UNITS[currency]),
                file=format_amount(offer["file_minor"], MINOR_UNITS[currency]),
                status=offer["status"],
            )
            for offer in batch.balance_offers
        ],
        row_count=len(batch.rows) + len(batch.fund_rows),
        to_review=sum(row.entry_id is None and not row.skipped for row in batch.rows)
        + sum(row.to_review for row in batch.fund_rows),
        created_at=batch.created_at,
    )


def _pair(leg: Leg) -> PairOut:
    return PairOut(
        row_id=leg.row_id,
        entry_id=leg.entry_id,
        account_id=leg.account_id,
        date=leg.date,
        label=leg.label,
    )


def _suggestion(suggestion: Suggestion) -> SuggestionOut:
    pair = suggestion.pair
    fields = {k: v for k, v in asdict(suggestion).items() if k != "pair"}
    return SuggestionOut(**fields, pair=None if pair is None else _pair(pair))


def _row(row: ImportRow, units: int, suggestion: Suggestion | None, tie: bool) -> RowOut:
    return RowOut(
        id=row.id,
        date=row.date,
        value_date=row.value_date,
        label=row.label,
        extra=row.extra,
        amount=format_amount(row.amount_minor, units),
        balance=format_amount(row.balance_minor, units),
        conflict_with_id=row.conflict_with_id,
        entry_id=row.entry_id,
        skipped=row.skipped,
        suggestion=None if suggestion is None else _suggestion(suggestion),
        bizum=is_bizum(row.label),
        several_pairs=tie,
    )


@router.post("/api/accounts/{account_id}/imports", status_code=201)
def upload(
    account_id: int,
    source: Literal["caixabank", "inversis", "revolut", "inversis_funds"],
    data: Annotated[bytes, Depends(file_body)],
    db: Db,
) -> UploadOut:
    try:
        result = service.upload(db, account_id, source, data)
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except (InvalidFile, InvalidImport) as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return UploadOut(
        batch=_batch(db, result.batch) if result.batch else None,
        new=result.new,
        already_imported=result.already_imported,
        conflicts=result.conflicts,
        changed=list(result.changed),
    )


@router.get("/api/imports")
def list_batches(db: Db) -> list[BatchOut]:
    return [_batch(db, batch) for batch in service.list_batches(db)]


@router.get("/api/imports/{batch_id}")
def get_batch(batch_id: int, db: Db) -> BatchDetail:
    try:
        return _detail(db, service.get_batch(db, batch_id))
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


def _buy(match: BuyMatch) -> BuyOut:
    return BuyOut(
        accounts=match.accounts,
        pair=None if match.pair is None else _pair(match.pair),
        pairs=[_pair(leg) for leg in match.pairs],
        conflict=None if match.conflict is None else _pair(match.conflict),
    )


def _fund_row(row: StagedFundRow, units: int, match: BuyMatch | None) -> FundRowOut:
    operation = operation_of(row.kind)
    return FundRowOut(
        id=row.id,
        operation_date=row.operation_date,
        settlement_date=row.settlement_date,
        order_number=row.order_number,
        market=row.market,
        kind=row.kind,
        operation=None if operation is None else operation.name.lower(),
        isin=row.isin,
        fund=row.fund,
        units=row.units,
        price=row.price,
        amount=format_amount(row.amount_minor, units),
        entry_ids=[link.entry_id for link in row.links],
        skipped=row.skipped,
        buy=None if match is None else _buy(match),
    )


def _detail(db: Session, batch: ImportBatch) -> BatchDetail:
    units = _units(db, batch)
    suggested = service.suggestions(db, batch)
    rows = [
        _row(row, units, suggested.by_row.get(row.id), row.id in suggested.ties)
        for row in batch.rows
    ]
    buys = service.buy_matches(db, batch)
    fund_rows = [_fund_row(row, units, buys.get(row.id)) for row in batch.fund_rows]
    return BatchDetail(**_batch(db, batch).model_dump(), rows=rows, fund_rows=fund_rows)


# Review and confirm (#135)


class ChoiceIn(BaseModel):
    row_id: int
    template: Template
    category_id: int | None = None
    to_account_id: int | None = None  # a transfer's other account
    pair_row_id: int | None = None  # a transfer's other leg (#137): a row of another import
    pair_entry_id: int | None = None  # or a transfer entry already there; a buy's as well
    split: SplitIn | None = None  # a split of a money-out row: the shares add up to the row


class ConfirmIn(BaseModel):
    rows: list[ChoiceIn]


class RowIds(BaseModel):
    row_ids: list[int]


class ClosingBalanceIn(BaseModel):
    replace: bool = False  # replace a different balance already recorded on that date


class ClosingBalanceOut(BaseModel):
    date: date
    amount: str


def _changed(db: Session, change: Callable[[], ImportBatch]) -> BatchDetail:
    try:
        return _detail(db, change())
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except InvalidImport as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.post("/api/imports/{batch_id}/confirm")
def confirm(
    batch_id: int,
    form: ConfirmIn,
    db: Db,
    confirm_closed: bool = False,
    confirm_alone: bool = False,
) -> BatchDetail:
    """409 `pair_exists` for buys sent without a pair while a cash row or a transfer matches
    them, also a cash row whose transfer only another open buy explains, and for buys sent with
    a cash row while a transfer typed by hand matches them, unless `confirm_alone`: the cash
    could count twice (ADR-0026)."""
    choices = [
        service.Choice(**choice.model_dump(exclude={"split"}), split=split_draft(choice.split))
        for choice in form.rows
    ]
    try:
        return _changed(
            db, lambda: service.confirm(db, batch_id, choices, confirm_closed, confirm_alone)
        )
    except service.PairExists as e:
        detail = {"code": "pair_exists", "row_ids": e.row_ids}
        raise HTTPException(status_code=409, detail=detail) from e


@router.post("/api/imports/{batch_id}/skip")
def skip(batch_id: int, form: RowIds, db: Db) -> BatchDetail:
    return _changed(db, lambda: service.skip(db, batch_id, form.row_ids, skipped=True))


@router.post("/api/imports/{batch_id}/unskip")
def unskip(batch_id: int, form: RowIds, db: Db) -> BatchDetail:
    return _changed(db, lambda: service.skip(db, batch_id, form.row_ids, skipped=False))


@router.get("/api/imports/{batch_id}/rows/{row_id}/pairs")
def pairs(batch_id: int, row_id: int, db: Db) -> list[PairOut]:
    """What an open row can be paired with as a transfer: any date, nearest first, 10 at most."""
    try:
        return [_pair(leg) for leg in service.pairs(db, batch_id, row_id)]
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except InvalidImport as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.put("/api/imports/{batch_id}/closing-balance")
def closing_balance(
    batch_id: int, form: ClosingBalanceIn, db: Db, confirm_closed: bool = False
) -> ClosingBalanceOut:
    try:
        units = _units(db, service.get_batch(db, batch_id))
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    try:
        balance = service.record_closing_balance(db, batch_id, form.replace, confirm_closed)
    except InvalidImport as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except service.BalanceConflict as e:
        detail = {
            "message": str(e),
            "yours": format_amount(e.yours_minor, units),
            "file": format_amount(e.file_minor, units),
        }
        raise HTTPException(status_code=409, detail=detail) from e
    return ClosingBalanceOut(date=balance.date, amount=format_amount(balance.amount_minor, units))


class BalanceOfferIn(BaseModel):
    accept: bool  # false: keep the recorded balance


@router.put("/api/imports/{batch_id}/balance-offers/{on}", status_code=204)
def balance_offer(
    batch_id: int, on: date, form: BalanceOfferIn, db: Db, confirm_closed: bool = False
) -> None:
    """Answer an offer: accepting sets the day's balance to the file's (#180)."""
    try:
        service.answer_offer(db, batch_id, on, form.accept, confirm_closed)
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    except InvalidImport as e:
        raise HTTPException(status_code=422, detail=str(e)) from e


@router.delete("/api/imports/{batch_id}", status_code=204)
def undo(batch_id: int, db: Db, confirm_closed: bool = False) -> None:
    """Delete the import with the entries it created and the balance record it created."""
    try:
        service.undo(db, batch_id, confirm_closed)
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
