"""Imports API. The file is the raw request body, read in memory and never stored.

Amounts travel as decimal strings, never JSON numbers (no floats).
"""

from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from fullscope.auth.routes import require_session
from fullscope.balances.core import format_amount
from fullscope.db import get_db
from fullscope.imports import service
from fullscope.imports.core import InvalidImport
from fullscope.imports.models import ImportBatch, ImportRow
from fullscope.imports.profile import InvalidFile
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


class BatchOut(BaseModel):
    id: int
    account_id: int
    source: str
    first_date: date
    last_date: date
    balance_misses: list[date]
    created_at: datetime


class RowOut(BaseModel):
    id: int
    date: date
    value_date: date
    label: str
    extra: str
    amount: str
    balance: str
    conflict_with_id: int | None


class BatchDetail(BatchOut):
    rows: list[RowOut]


class UploadOut(BaseModel):
    batch: BatchOut | None  # null when the file has nothing new
    new: int
    already_imported: int
    conflicts: int


def _batch(batch: ImportBatch) -> BatchOut:
    return BatchOut(
        id=batch.id,
        account_id=batch.account_id,
        source=batch.source,
        first_date=batch.first_date,
        last_date=batch.last_date,
        balance_misses=[date.fromisoformat(day) for day in batch.balance_misses],
        created_at=batch.created_at,
    )


def _row(row: ImportRow, units: int) -> RowOut:
    return RowOut(
        id=row.id,
        date=row.date,
        value_date=row.value_date,
        label=row.label,
        extra=row.extra,
        amount=format_amount(row.amount_minor, units),
        balance=format_amount(row.balance_minor, units),
        conflict_with_id=row.conflict_with_id,
    )


@router.post("/api/accounts/{account_id}/imports", status_code=201)
def upload(
    account_id: int,
    source: Literal["caixabank"],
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
        batch=_batch(result.batch) if result.batch else None,
        new=result.new,
        already_imported=result.already_imported,
        conflicts=result.conflicts,
    )


@router.get("/api/imports")
def list_batches(db: Db) -> list[BatchOut]:
    return [_batch(batch) for batch in service.list_batches(db)]


@router.get("/api/imports/{batch_id}")
def get_batch(batch_id: int, db: Db) -> BatchDetail:
    try:
        batch = service.get_batch(db, batch_id)
    except service.NotFound as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    units = MINOR_UNITS[service.currency_of(db, batch)]
    return BatchDetail(**_batch(batch).model_dump(), rows=[_row(row, units) for row in batch.rows])
