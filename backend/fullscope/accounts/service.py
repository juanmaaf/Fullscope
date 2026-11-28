"""Create, list, change and delete accounts."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from fullscope.accounts.core import AccountType
from fullscope.accounts.models import Account
from fullscope.money.currencies import MINOR_UNITS

NAME_MAX = 100


class InvalidAccount(Exception):
    pass


class DuplicateName(Exception):
    pass


class NotFound(Exception):
    pass


def list_accounts(db: Session) -> list[Account]:
    return list(db.scalars(select(Account).order_by(Account.name_key)))


def _set_name(db: Session, account: Account, name: str) -> None:
    name = name.strip()
    if not 1 <= len(name) <= NAME_MAX:
        raise InvalidAccount(f"Name must be 1 to {NAME_MAX} characters.")
    key = name.casefold()
    same = select(Account.id).where(Account.name_key == key, Account.id != account.id)
    if db.scalar(same) is not None:
        raise DuplicateName(f"An account named {name!r} already exists.")
    account.name, account.name_key = name, key


def create_account(db: Session, name: str, account_type: AccountType, currency: str) -> Account:
    currency = currency.strip().upper()
    if currency not in MINOR_UNITS:
        raise InvalidAccount(f"{currency!r} is not an ISO 4217 currency code.")
    account = Account(type=account_type, currency=currency, created_at=datetime.now(UTC))
    _set_name(db, account, name)
    db.add(account)
    db.commit()
    return account


def _get(db: Session, account_id: int) -> Account:
    account = db.get(Account, account_id)
    if account is None:
        raise NotFound
    return account


def update_account(
    db: Session, account_id: int, name: str | None, account_type: AccountType | None
) -> Account:
    """Change the name or type. The currency is fixed: it gives recorded amounts their meaning."""
    account = _get(db, account_id)
    if name is not None:
        _set_name(db, account, name)
    if account_type is not None:
        account.type = account_type
    db.commit()
    return account


def delete_account(db: Session, account_id: int) -> None:
    db.delete(_get(db, account_id))
    db.commit()
