"""Record, list and delete an account's balances."""

from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from fullscope.accounts.models import Account
from fullscope.balances.core import parse_amount
from fullscope.balances.models import Balance
from fullscope.closing import service as closing
from fullscope.money.currencies import MINOR_UNITS


class NotFound(Exception):
    pass


def get_account(db: Session, account_id: int) -> Account:
    account = db.get(Account, account_id)
    if account is None:
        raise NotFound("No such account.")
    return account


def list_balances(db: Session, account_id: int) -> list[Balance]:
    newest_first = (
        select(Balance).where(Balance.account_id == account_id).order_by(Balance.date.desc())
    )
    return list(db.scalars(newest_first))


def _find(db: Session, account_id: int, on: date) -> Balance | None:
    return db.scalar(select(Balance).where(Balance.account_id == account_id, Balance.date == on))


def record_balance(
    db: Session, account_id: int, on: date, amount: str, confirmed: bool = False
) -> Balance:
    """Create the balance on that date, or replace the one already there."""
    account = get_account(db, account_id)
    minor = parse_amount(amount, MINOR_UNITS[account.currency])
    closing.check_open(db, [on], confirmed)  # #139
    balance = _find(db, account_id, on)
    if balance is None:
        balance = Balance(account_id=account_id, date=on, created_at=datetime.now(UTC))
        db.add(balance)
    balance.amount_minor = minor
    db.commit()
    return balance


def delete_balance(db: Session, account_id: int, on: date, confirmed: bool = False) -> None:
    balance = _find(db, account_id, on)
    if balance is None:
        raise NotFound("No balance on that date.")
    closing.check_open(db, [on], confirmed)  # #139
    db.delete(balance)
    db.commit()
