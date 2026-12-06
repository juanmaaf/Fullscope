"""Export everything to the documented format (docs/using/export-format.md).

Import loads it into an empty install with the same rules as the API, in one transaction:
any error writes nothing.
No account credentials or sessions are exported.
"""

import json
from datetime import UTC, date, datetime
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from fullscope.accounts import service as accounts_service
from fullscope.accounts.core import AccountType
from fullscope.accounts.models import Account
from fullscope.balances.core import InvalidAmount, format_amount, parse_amount
from fullscope.balances.models import Balance
from fullscope.money.currencies import MINOR_UNITS
from fullscope.rates.core import InvalidRate, check_rate
from fullscope.rates.models import BaseCurrency, ExchangeRate

FORMAT = "fullscope"
VERSION = 1


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BalanceItem(_Strict):
    date: date
    amount: str


class AccountItem(_Strict):
    name: str
    type: AccountType
    currency: str
    balances: list[BalanceItem]


class RateItem(_Strict):
    currency: str
    date: date
    rate: str


class ExportFile(_Strict):
    format: Literal["fullscope"]
    version: Literal[1]
    exported_at: datetime
    base_currency: str | None
    accounts: list[AccountItem]
    rates: list[RateItem]


class InvalidImport(ValueError):
    pass


class NotEmpty(Exception):
    pass


def export(db: Session) -> ExportFile:
    balances: dict[int, list[BalanceItem]] = {}
    for b in db.scalars(select(Balance).order_by(Balance.date)):
        account = db.get_one(Account, b.account_id)
        amount = format_amount(b.amount_minor, MINOR_UNITS[account.currency])
        balances.setdefault(b.account_id, []).append(BalanceItem(date=b.date, amount=amount))
    return ExportFile(
        format=FORMAT,
        version=VERSION,
        exported_at=datetime.now(UTC),
        base_currency=db.scalar(select(BaseCurrency.code)),
        accounts=[
            AccountItem(
                name=a.name,
                type=AccountType(a.type),
                currency=a.currency,
                balances=balances.get(a.id, []),
            )
            for a in db.scalars(select(Account).order_by(Account.name_key))
        ],
        rates=[
            RateItem(currency=r.currency, date=r.date, rate=r.rate)
            for r in db.scalars(
                select(ExchangeRate).order_by(ExchangeRate.currency, ExchangeRate.date)
            )
        ],
    )


def parse(data: Any) -> ExportFile:
    """Check the format and version first, for a clear message, then the whole file."""
    fields = cast(dict[str, Any], data) if isinstance(data, dict) else {}
    if fields.get("format") != FORMAT:
        raise InvalidImport("Not a Fullscope export file.")
    version = fields.get("version")
    # type() and not isinstance(): true is an int in Python, and Pydantic takes true or 1.0 as 1.
    if type(version) is not int:
        raise InvalidImport("version: Input should be 1")
    if version > VERSION:
        raise InvalidImport("This file was made by a newer Fullscope. Upgrade first.")
    try:
        # Strict JSON mode: dates must be "YYYY-MM-DD" strings (lax mode would turn a
        # number into a date).
        return ExportFile.model_validate_json(json.dumps(data), strict=True)
    except ValidationError as e:
        first = e.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise InvalidImport(f"{where}: {first['msg']}") from e


def _is_empty(db: Session) -> bool:
    return all(
        db.scalar(select(model).limit(1)) is None for model in (Account, ExchangeRate, BaseCurrency)
    )


def _currency(code: str, where: str) -> str:
    if code not in MINOR_UNITS:
        raise InvalidImport(f"{where}: {code!r} is not an ISO 4217 currency code.")
    return code


def import_file(db: Session, data: ExportFile) -> None:
    if not _is_empty(db):
        raise NotEmpty(
            "Import only works on an empty Fullscope: no accounts, rates or base currency."
        )
    try:
        _write(db, data)
    except Exception:
        db.rollback()
        raise
    db.commit()


def _write(db: Session, data: ExportFile) -> None:
    now = datetime.now(UTC)
    base = data.base_currency
    if base is not None:
        db.add(BaseCurrency(id=1, code=_currency(base, "base_currency"), set_at=now))

    for i, item in enumerate(data.accounts):
        where = f"accounts.{i} ({item.name})"
        account = Account(type=item.type, currency=_currency(item.currency, where), created_at=now)
        try:
            accounts_service.set_name(db, account, item.name)
        except (accounts_service.InvalidAccount, accounts_service.DuplicateName) as e:
            raise InvalidImport(f"{where}: {e}") from e
        db.add(account)
        db.flush()  # gives the account its id, and makes its name count for duplicates
        seen: set[date] = set()
        for j, b in enumerate(item.balances):
            if b.date in seen:
                raise InvalidImport(f"{where}.balances.{j}: a second balance on {b.date}.")
            seen.add(b.date)
            try:
                minor = parse_amount(b.amount, MINOR_UNITS[account.currency])
            except InvalidAmount as e:
                raise InvalidImport(f"{where}.balances.{j}: {e}") from e
            db.add(Balance(account_id=account.id, date=b.date, amount_minor=minor, created_at=now))

    seen_rates: set[tuple[str, date]] = set()
    for i, r in enumerate(data.rates):
        where = f"rates.{i}"
        currency = _currency(r.currency, where)
        if base is None or currency == base:
            raise InvalidImport(f"{where}: a rate needs a base currency other than {currency}.")
        if (currency, r.date) in seen_rates:
            raise InvalidImport(f"{where}: a second {currency} rate on {r.date}.")
        seen_rates.add((currency, r.date))
        try:
            rate = check_rate(r.rate)
        except InvalidRate as e:
            raise InvalidImport(f"{where}: {e}") from e
        db.add(ExchangeRate(currency=currency, date=r.date, rate=rate, created_at=now))
