"""Base currency and exchange rates API. Rates travel as decimal strings, never JSON numbers."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from fullscope.auth.routes import require_session
from fullscope.db import get_db
from fullscope.rates import service
from fullscope.rates.core import InvalidRate
from fullscope.rates.models import ExchangeRate

router = APIRouter(prefix="/api", tags=["rates"], dependencies=[Depends(require_session)])
Db = Annotated[Session, Depends(get_db)]


class BaseCurrencyIO(BaseModel):
    code: str | None


class RateIn(BaseModel):
    rate: str


class RateOut(BaseModel):
    currency: str
    date: date
    rate: str


def _http_error(e: Exception) -> HTTPException:
    if isinstance(e, service.Conflict):
        return HTTPException(status_code=409, detail=str(e))
    if isinstance(e, service.NotFound):
        return HTTPException(status_code=404, detail=str(e))
    return HTTPException(status_code=422, detail=str(e))


def _out(rate: ExchangeRate) -> RateOut:
    return RateOut(currency=rate.currency, date=rate.date, rate=rate.rate)


@router.get("/base-currency")
def get_base_currency(db: Db) -> BaseCurrencyIO:
    return BaseCurrencyIO(code=service.get_base(db))


@router.put("/base-currency")
def set_base_currency(form: BaseCurrencyIO, db: Db) -> BaseCurrencyIO:
    try:
        return BaseCurrencyIO(code=service.set_base(db, form.code or ""))
    except (service.InvalidCurrency, service.Conflict) as e:
        raise _http_error(e) from e


@router.get("/rates")
def list_rates(db: Db) -> list[RateOut]:
    return [_out(r) for r in service.list_rates(db)]


@router.put("/rates/{currency}/{on}")
def record_rate(currency: str, on: date, form: RateIn, db: Db) -> RateOut:
    try:
        return _out(service.record_rate(db, currency, on, form.rate))
    except (service.InvalidCurrency, service.Conflict, InvalidRate) as e:
        raise _http_error(e) from e


@router.delete("/rates/{currency}/{on}", status_code=204)
def delete_rate(currency: str, on: date, db: Db) -> None:
    try:
        service.delete_rate(db, currency, on)
    except service.NotFound as e:
        raise _http_error(e) from e
