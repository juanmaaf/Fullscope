"""Choose the base currency once; record, list and delete exchange rates."""

from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from fullscope.money.currencies import MINOR_UNITS
from fullscope.networth.core import Rates
from fullscope.rates.core import check_rate
from fullscope.rates.models import BaseCurrency, ExchangeRate


class InvalidCurrency(ValueError):
    pass


class Conflict(Exception):
    """The base currency is already set, or not set yet."""


class NotFound(Exception):
    pass


def _currency(code: str) -> str:
    code = code.strip().upper()
    if code not in MINOR_UNITS:
        raise InvalidCurrency(f"{code!r} is not an ISO 4217 currency code.")
    return code


def get_base(db: Session) -> str | None:
    return db.scalar(select(BaseCurrency.code))


def set_base(db: Session, code: str) -> str:
    """Set once: every rate is relative to it, so it can't change in v0.1.0."""
    code = _currency(code)
    if get_base(db) is not None:
        raise Conflict("The base currency is already set and can't be changed.")
    db.add(BaseCurrency(id=1, code=code, set_at=datetime.now(UTC)))
    db.commit()
    return code


def list_rates(db: Session) -> list[ExchangeRate]:
    by_currency_newest_first = select(ExchangeRate).order_by(
        ExchangeRate.currency, ExchangeRate.date.desc()
    )
    return list(db.scalars(by_currency_newest_first))


def by_currency(db: Session) -> Rates:
    """Every rate, as the conversion rule in networth.core takes them."""
    rates: Rates = {}
    for r in list_rates(db):
        rates.setdefault(r.currency, []).append((r.date, r.rate))
    return rates


def _find(db: Session, currency: str, on: date) -> ExchangeRate | None:
    query = select(ExchangeRate).where(ExchangeRate.currency == currency, ExchangeRate.date == on)
    return db.scalar(query)


def record_rate(db: Session, currency: str, on: date, rate: str) -> ExchangeRate:
    """Create the rate for that currency and date, or replace the one already there."""
    base = get_base(db)
    if base is None:
        raise Conflict("Choose the base currency first.")
    currency = _currency(currency)
    if currency == base:
        raise InvalidCurrency(f"{currency} is the base currency; it needs no rate.")
    rate = check_rate(rate)
    found = _find(db, currency, on)
    if found is None:
        found = ExchangeRate(currency=currency, date=on, created_at=datetime.now(UTC))
        db.add(found)
    found.rate = rate
    db.commit()
    return found


def delete_rate(db: Session, currency: str, on: date) -> None:
    found = _find(db, currency.strip().upper(), on)
    if found is None:
        raise NotFound("No rate for that currency on that date.")
    db.delete(found)
    db.commit()
