"""Load the month's postings, the wallets' cash spending and the rates, then apply core."""

from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from fullscope.categories.models import Category
from fullscope.flags import service as flags
from fullscope.journal.chart import CATEGORY_PARENTS, Kind, system_account
from fullscope.journal.models import Entry
from fullscope.networth.core import Rates
from fullscope.rates import service as rates_service
from fullscope.rates.models import ExchangeRate
from fullscope.statement import core

CASH_SPENDING = "629.EF"
DEPRECIATION = "681"


class NoBaseCurrency(Exception):
    pass


def _items(db: Session, start: date, end: date) -> list[core.Item]:
    parents = {c.id: c.parent_code for c in db.scalars(select(Category))}
    entries = db.scalars(
        select(Entry)
        .options(selectinload(Entry.postings))
        .where(Entry.date >= start, Entry.date <= end)
    )
    items: list[core.Item] = []
    for entry in entries:
        account_id = next((p.account_id for p in entry.postings if p.account_id), None)
        for p in entry.postings:
            if p.category_id is not None:
                line = parents[p.category_id]
                kind = CATEGORY_PARENTS[line]
            elif p.system_code is not None and (found := system_account(p.system_code)):
                line, kind = p.system_code, found.kind
            else:
                continue
            if kind not in (Kind.INCOME, Kind.EXPENSE):
                continue
            minor = -p.amount_minor if kind == Kind.INCOME else p.amount_minor
            items.append(
                core.Item(
                    line=line,
                    kind=kind,
                    date=entry.date,
                    currency=p.currency,
                    minor=minor,
                    entry_id=entry.id,
                    note=entry.note,
                    account_id=account_id,
                    category_id=p.category_id,
                )
            )
    computed = [(CASH_SPENDING, p) for p in flags.wallet_spending(db)]
    computed += [(DEPRECIATION, p) for p in flags.vehicle_depreciation(db)]
    for code, (spent, currency) in computed:
        if start <= spent.end <= end:  # dated on the later count or value (ADR-0021)
            items.append(
                core.Item(
                    line=code,
                    kind=Kind.EXPENSE,
                    date=spent.end,
                    currency=currency,
                    minor=spent.amount_minor,
                    entry_id=None,
                    note=None,
                    account_id=spent.account_id,
                    category_id=None,
                )
            )
    return items


def month(db: Session, start: date, end: date) -> core.Statement:
    base = rates_service.get_base(db)
    if base is None:
        raise NoBaseCurrency("Choose the currency for totals first.")
    rates: Rates = defaultdict(list)
    for r in db.scalars(select(ExchangeRate)):
        rates[r.currency].append((r.date, r.rate))
    return core.statement(start, end, base, _items(db, start, end), rates)
