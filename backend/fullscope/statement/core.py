"""A month's income statement (#163), pure.

1. A line per PGC parent of a category, and per income or expense system account (7632, 6300,
   629.EF, 681), with any amount in the period. Transfers, money in transit and equity
   (opening net worth, unexplained changes, unrealised gains, exchange differences) never count.
2. Income is shown positive when credited, expenses when debited; a refund lowers its line.
3. Each amount is translated at the latest rate on or before its own date, rounded once, half
   away from zero (ADR-0020, ADR-0021). A line is the sum of its rounded rows, and the totals
   the sum of their lines. An amount with no rate is left out and named in `missing`.
4. A wallet's cash spending and a vehicle's depreciation are dated on the later count or value
   (ADR-0021), so a period between two lands wholly in the later one's month.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from fullscope.journal.chart import Kind
from fullscope.networth.core import Rates, convert, latest_on_or_before


@dataclass(frozen=True)
class Item:
    """One amount behind a line."""

    line: str  # the category's PGC parent, or the system account's code
    kind: Kind  # INCOME or EXPENSE
    date: date
    currency: str
    minor: int  # as shown on its line: positive raises it
    entry_id: int | None  # None: worked out from balances (cash spending, depreciation)
    note: str | None
    account_id: int | None  # the user's account it moved through
    category_id: int | None


@dataclass(frozen=True)
class Row:
    item: Item
    base_minor: int
    rate: str | None  # None: already in the base currency


@dataclass(frozen=True)
class Line:
    code: str
    kind: Kind
    total_minor: int  # the sum of its rows' base_minor
    rows: list[Row]  # oldest first


@dataclass(frozen=True)
class Statement:
    start: date
    end: date
    base: str
    income: list[Line]
    expenses: list[Line]
    income_minor: int
    expenses_minor: int
    result_minor: int  # income - expenses: what was saved
    missing: list[tuple[str, date]]  # (currency, date) of each amount left out for want of a rate


def _row(item: Item, base: str, rates: Rates) -> Row | None:
    if item.currency == base:
        return Row(item, item.minor, None)
    found = latest_on_or_before(rates.get(item.currency, []), item.date)
    if found is None:
        return None
    return Row(item, convert(item.minor, item.currency, found[1], base), found[1])


def statement(start: date, end: date, base: str, items: list[Item], rates: Rates) -> Statement:
    """The statement from `start` to `end`, both included."""
    rows: dict[tuple[Kind, str], list[Row]] = defaultdict(list)
    missing: set[tuple[str, date]] = set()
    for item in sorted(items, key=lambda i: (i.date, i.entry_id or 0)):
        if not start <= item.date <= end:
            continue
        row = _row(item, base, rates)
        if row is None:
            missing.add((item.currency, item.date))
        else:
            rows[item.kind, item.line].append(row)
    lines = {
        kind: [
            Line(code, kind, sum(r.base_minor for r in found), found)
            for (of, code), found in sorted(rows.items())
            if of == kind
        ]
        for kind in (Kind.INCOME, Kind.EXPENSE)
    }
    income = sum(line.total_minor for line in lines[Kind.INCOME])
    expenses = sum(line.total_minor for line in lines[Kind.EXPENSE])
    return Statement(
        start=start,
        end=end,
        base=base,
        income=lines[Kind.INCOME],
        expenses=lines[Kind.EXPENSE],
        income_minor=income,
        expenses_minor=expenses,
        result_minor=income - expenses,
        missing=sorted(missing),
    )
