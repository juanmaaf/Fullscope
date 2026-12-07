"""Load each flagged, wallet or vehicle account's balances and postings, then apply core."""

from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from fullscope.accounts.core import AccountType, Kind, kind_of
from fullscope.accounts.models import Account
from fullscope.balances.models import Balance
from fullscope.flags.core import Flag, cash_spending, depreciation, gaps
from fullscope.journal.chart import Role, system_account_of
from fullscope.journal.models import Entry, Posting


def open_flags(db: Session, account_id: int | None = None) -> list[tuple[Flag, str]]:
    """Each open flag with its account's currency: the oldest first, then by account."""
    return _periods(db, Role.FLAGGED, account_id)


def wallet_spending(db: Session, account_id: int | None = None) -> list[tuple[Flag, str]]:
    """Each wallet's cash spending between counts, as open_flags orders it (#160)."""
    return _periods(db, Role.WALLET, account_id)


def vehicle_depreciation(db: Session, account_id: int | None = None) -> list[tuple[Flag, str]]:
    """Each vehicle's depreciation between two values, as open_flags orders it (#165)."""
    return _periods(db, Role.DEPRECIATION, account_id)


_FIND = {Role.FLAGGED: gaps, Role.WALLET: cash_spending, Role.DEPRECIATION: depreciation}


def _periods(db: Session, role: Role, account_id: int | None) -> list[tuple[Flag, str]]:
    """The accounts with this role, each period between two balances that the entries miss."""
    find = _FIND[role]
    query = select(Account)
    if account_id is not None:
        query = query.where(Account.id == account_id)
    accounts = [a for a in db.scalars(query) if system_account_of(AccountType(a.type)).role == role]
    ids = [a.id for a in accounts]
    balances: dict[int, list[tuple[date, int]]] = defaultdict(list)
    for b in db.scalars(select(Balance).where(Balance.account_id.in_(ids))):
        balances[b.account_id].append((b.date, b.amount_minor))
    postings: dict[int, list[tuple[date, int]]] = defaultdict(list)
    rows = db.execute(
        select(Posting.account_id, Entry.date, Posting.amount_minor)
        .join(Entry)
        .where(Posting.account_id.in_(ids))
    )
    for posting_account, day, minor in rows:
        if posting_account is not None:
            postings[posting_account].append((day, minor))
    found: list[tuple[Flag, str]] = []
    for a in accounts:
        # A liability's amount is what's owed: a credit (negative posting) raises it.
        sign = 1 if kind_of(AccountType(a.type)) == Kind.ASSET else -1
        changes = [(day, sign * minor) for day, minor in postings[a.id]]
        found += [(flag, a.currency) for flag in find(a.id, balances[a.id], changes)]
    return sorted(found, key=lambda item: (item[0].start, item[0].account_id))
