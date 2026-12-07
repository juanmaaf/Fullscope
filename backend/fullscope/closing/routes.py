"""Close API: the closed date, and moving it (#139)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from fullscope.auth.routes import require_session
from fullscope.closing import service
from fullscope.db import get_db
from fullscope.flags.routes import flag_out

router = APIRouter(prefix="/api/close", tags=["close"], dependencies=[Depends(require_session)])
Db = Annotated[Session, Depends(get_db)]


class CloseOut(BaseModel):
    closed_through: date | None  # None: nothing closed


class CloseIn(BaseModel):
    through: date | None  # a month's last day; earlier reopens, None reopens everything


@router.get("")
def get_close(db: Db) -> CloseOut:
    return CloseOut(closed_through=service.closed_through(db))


@router.put("")
def set_close(form: CloseIn, db: Db) -> CloseOut:
    """409 with the gaps that block it when closing forward while they start on or before."""
    try:
        service.set_closed_through(db, form.through)
    except service.NotMonthEnd as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    except service.OpenFlags as e:
        flags = [flag_out(flag, currency).model_dump(mode="json") for flag, currency in e.flags]
        raise HTTPException(status_code=409, detail={"message": str(e), "flags": flags}) from e
    return CloseOut(closed_through=form.through)
