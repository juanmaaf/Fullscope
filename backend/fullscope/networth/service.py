"""Load accounts, balances, postings and rates, then apply the rule in core.py."""

from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from fullscope.accounts.core import AccountType
from fullscope.accounts.models import Account
from fullscope.balances.models import Balance
from fullscope.journal.chart import TRANSIT
from fullscope.journal.models import Entry, Posting
from fullscope.networth import core
from fullscope.rates import service as rates_service
from fullscope.rates.models import ExchangeRate


class NoBaseCurrency(Exception):
    pass


def _load(db: Session) -> tuple[str, list[core.AccountData], core.Rates]:
    base = rates_service.get_base(db)
    if base is None:
        raise NoBaseCurrency("Choose the currency for totals first.")
    balances: dict[int, list[tuple[date, int]]] = defaultdict(list)
    for b in db.scalars(select(Balance)):
        balances[b.account_id].append((b.date, b.amount_minor))
    postings: dict[int, list[tuple[date, int]]] = defaultdict(list)
    transit: dict[str, list[tuple[date, int]]] = defaultdict(list)  # by currency
    rows = db.execute(
        select(
            Posting.account_id,
            Posting.system_code,
            Posting.currency,
            Entry.date,
            Posting.amount_minor,
        ).join(Entry)
    )
    for account_id, system_code, currency, day, amount_minor in rows:
        if account_id is not None:
            postings[account_id].append((day, amount_minor))
        elif system_code == TRANSIT:  # other system accounts don't count here
            transit[currency].append((day, amount_minor))
    accounts = [
        core.AccountData(
            id=a.id,
            name=a.name,
            type=AccountType(a.type),
            currency=a.currency,
            balances=balances[a.id],
            postings=postings[a.id],
        )
        for a in db.scalars(select(Account).order_by(Account.name_key))
    ]
    # Money in transit (#138): one line per currency, with no account and no balances.
    accounts += [
        core.AccountData(None, None, AccountType.CASH, currency, [], transit[currency])
        for currency in sorted(transit)
    ]
    rates: core.Rates = defaultdict(list)
    for r in db.scalars(select(ExchangeRate)):
        rates[r.currency].append((r.date, r.rate))
    return base, accounts, rates


def on_date(db: Session, on: date) -> core.NetWorth:
    return core.net_worth(on, *_load(db))


def over_time(db: Session, until: date) -> list[core.NetWorth]:
    base, accounts, rates = _load(db)
    return core.history(base, accounts, rates, until)


def allocation_on(db: Session, on: date) -> core.Allocation:
    return core.allocation(on, *_load(db))
