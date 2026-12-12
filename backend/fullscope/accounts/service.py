"""Create, list, change and delete accounts."""

import re
from collections import defaultdict
from datetime import UTC, date, datetime

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.orm import Session

from fullscope.accounts.core import FUNDS, ISIN_PATTERN, UNITS_PATTERN, AccountType, Kind, kind_of
from fullscope.accounts.models import Account
from fullscope.balances.models import Balance
from fullscope.closing import service as closing
from fullscope.journal.models import Entry, Posting
from fullscope.money.currencies import MINOR_UNITS
from fullscope.networth.core import AccountData, amount_on, latest_on_or_before

NAME_MAX = 100


class InvalidAccount(Exception):
    pass


class DuplicateName(Exception):
    pass


class NotFound(Exception):
    pass


class HasEntries(Exception):
    pass


def _mine(account_id: int) -> ColumnElement[bool]:
    """The account's postings, and a fund's 133 postings (ADR-0018)."""
    return or_(Posting.account_id == account_id, Posting.fund_account_id == account_id)


def _has_entries(db: Session, account_id: int) -> bool:
    return db.scalar(select(Posting.id).where(_mine(account_id))) is not None


def list_accounts(db: Session) -> list[Account]:
    return list(db.scalars(select(Account).order_by(Account.name_key)))


def latest_balances(db: Session, on: date) -> dict[int, tuple[date, int]]:
    """Account id -> (date, minor units) of its latest balance on or before `on`, as net worth."""
    by_account: dict[int, list[tuple[date, int]]] = defaultdict(list)
    for balance in db.scalars(select(Balance)):
        by_account[balance.account_id].append((balance.date, balance.amount_minor))
    found = {id_: latest_on_or_before(items, on) for id_, items in by_account.items()}
    return {id_: item for id_, item in found.items() if item is not None}


def person_amounts(db: Session, on: date) -> dict[int, tuple[date, int]]:
    """Person id -> (date of the last change, signed minor units) on `on`: the latest balance
    plus the entries since, as net worth counts it (ADR-0024). Most people have entries only."""
    people = {
        a.id: a for a in db.scalars(select(Account).where(Account.type == AccountType.PERSON))
    }
    balances: dict[int, list[tuple[date, int]]] = defaultdict(list)
    for b in db.scalars(select(Balance).where(Balance.account_id.in_(people))):
        balances[b.account_id].append((b.date, b.amount_minor))
    postings: dict[int, list[tuple[date, int]]] = defaultdict(list)
    rows = db.execute(
        select(Posting.account_id, Entry.date, Posting.amount_minor)
        .join(Entry)
        .where(Posting.account_id.in_(people))
    )
    for account_id, day, minor in rows:
        if account_id is not None:  # always, by the filter; for the type checker
            postings[account_id].append((day, minor))
    found: dict[int, tuple[date, int]] = {}
    for id_, person in people.items():
        data = AccountData(
            id_, person.name, AccountType.PERSON, person.currency, balances[id_], postings[id_]
        )
        amount = amount_on(data, on)
        if amount is None:
            continue
        balance, changes = amount
        days: list[date] = [
            d for d, _ in postings[id_] if d <= on and (balance is None or d > balance[0])
        ]
        if balance is not None:
            days.append(balance[0])
        last = max(days)
        found[id_] = (last, (balance[1] if balance else 0) + sum(changes))
    return found


def set_name(db: Session, account: Account, name: str) -> None:
    name = name.strip()
    if not 1 <= len(name) <= NAME_MAX:
        raise InvalidAccount(f"Name must be 1 to {NAME_MAX} characters.")
    key = name.casefold()
    same = select(Account.id).where(Account.name_key == key, Account.id != account.id)
    if db.scalar(same) is not None:
        raise DuplicateName(f"An account named {name!r} already exists.")
    account.name, account.name_key = name, key


def _set_reference(account: Account, isin: str | None, units: str | None) -> None:
    """A fund's ISIN and units (ADR-0018): None keeps what is there, blank clears it."""
    if isin is not None:
        isin = isin.strip().upper()
        if isin and not re.fullmatch(ISIN_PATTERN, isin):
            raise InvalidAccount("An ISIN has 12 characters, such as IE00B0000001.")
        account.isin = isin or None
    if units is not None:
        units = units.strip()
        if units and not re.fullmatch(UNITS_PATTERN, units):
            raise InvalidAccount("Units are a number, 0 or above, with 12 decimals at most.")
        account.units = units or None


def create_account(
    db: Session,
    name: str,
    account_type: AccountType,
    currency: str,
    isin: str | None = None,
    units: str | None = None,
) -> Account:
    currency = currency.strip().upper()
    if currency not in MINOR_UNITS:
        raise InvalidAccount(f"{currency!r} is not an ISO 4217 currency code.")
    account = Account(type=account_type, currency=currency, created_at=datetime.now(UTC))
    set_name(db, account, name)
    _set_reference(account, isin, units)
    db.add(account)
    db.commit()
    return account


def _get(db: Session, account_id: int) -> Account:
    account = db.get(Account, account_id)
    if account is None:
        raise NotFound
    return account


def update_account(
    db: Session,
    account_id: int,
    name: str | None,
    account_type: AccountType | None,
    confirmed: bool = False,
    isin: str | None = None,
    units: str | None = None,
) -> Account:
    """Change the name, the type, or a fund's ISIN and units.

    The currency is fixed, and with balances or entries recorded so is the kind: both give
    the recorded amounts their meaning (1000 held must not become 1000 owed). One exception:
    a liability and a person (#211, ADR-0024) hold the same debt with opposite signs, so the
    switch negates the recorded balances; entries already change both the same way. A new
    type changes allocation and which gaps are flagged, so with records in a closed month it
    needs the user's confirmation (#139).
    """
    account = _get(db, account_id)
    if name is not None:
        set_name(db, account, name)
    _set_reference(account, isin, units)
    if account_type is not None:
        old_type = AccountType(account.type)
        balances = list(db.scalars(select(Balance).where(Balance.account_id == account_id)))
        flips = _flips_sign(old_type, account_type)
        if flips and old_type == AccountType.PERSON and _ever_owes_you(db, account, balances):
            raise InvalidAccount(
                "This person owes you on some dates, so it can't become a liability."
            )
        changes_kind = kind_of(account_type) != kind_of(old_type)
        if changes_kind and not flips and (balances or _has_entries(db, account_id)):
            raise InvalidAccount(
                "This account has balances or entries, so it can't switch between asset"
                " and liability."
            )
        names_fund = select(Posting.id).where(Posting.fund_account_id == account_id)
        if account_type not in FUNDS and db.scalar(names_fund) is not None:
            raise InvalidAccount(
                "This fund has unrealised gain entries, so it stays a fund or pension plan."
            )
        if account_type != account.type:
            closing.check_open(db, _record_dates(db, account_id), confirmed)
        if flips:
            for balance in balances:
                balance.amount_minor = -balance.amount_minor
        account.type = account_type
    db.commit()
    return account


def _flips_sign(old: AccountType, new: AccountType) -> bool:
    """A liability (amount owed, positive) to a person (signed, negative when you owe), or back."""
    person = AccountType.PERSON
    return {kind_of(old), kind_of(new)} == {Kind.ASSET, Kind.LIABILITY} and person in (old, new)


def _ever_owes_you(db: Session, person: Account, balances: list[Balance]) -> bool:
    """Whether the person's amount, balances plus entries as net worth counts it (ADR-0024),
    is positive on any date with a record: a liability can't show a negative amount owed."""
    rows = db.execute(
        select(Entry.date, Posting.amount_minor).join(Entry).where(Posting.account_id == person.id)
    )
    data = AccountData(
        person.id,
        person.name,
        AccountType.PERSON,
        person.currency,
        [(b.date, b.amount_minor) for b in balances],
        [(day, minor) for day, minor in rows],
    )
    for day in _record_dates(db, person.id):
        amount = amount_on(data, day)
        if amount is not None:
            balance, changes = amount
            if (balance[1] if balance else 0) + sum(changes) > 0:
                return True
    return False


def _record_dates(db: Session, account_id: int) -> list[date]:
    """The dates of the account's balances and entries."""
    balances = select(Balance.date).where(Balance.account_id == account_id)
    entries = select(Entry.date).join(Posting).where(_mine(account_id))
    return list(db.scalars(balances)) + list(db.scalars(entries))


def delete_account(db: Session, account_id: int, confirmed: bool = False) -> None:
    """Its balances go with it, so a closed one needs the user's confirmation (#139)."""
    if _has_entries(db, account_id):
        raise HasEntries("This account has entries: delete them first.")
    account = _get(db, account_id)
    balance_dates = db.scalars(select(Balance.date).where(Balance.account_id == account_id))
    closing.check_open(db, balance_dates, confirmed)
    db.delete(account)
    db.commit()
