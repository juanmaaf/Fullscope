"""Budget bars for a month, pure (ADR-0023).

1. A limit is set on a target (an expense category, a PGC 6 parent, or cash spending 629.EF)
   from a month on; the limit for a month is the latest one set on or before it. A limit of
   None removes it from that month on.
2. Spent is the month's income statement (statement.core): a parent's or 629.EF's line total,
   or a category's rows within its line. Refunds lower it; other currencies are translated
   as the statement does.
3. Pace, the current month only: the limit times the day's share of the month, rounded once,
   half away from zero. Display only, never stored.
"""

import calendar
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fullscope.statement.core import Row, Statement


@dataclass(frozen=True)
class Target:
    """Exactly one is set."""

    category_id: int | None = None
    line: str | None = None  # a PGC 6 parent code, or 629.EF


@dataclass(frozen=True)
class Limit:
    target: Target
    month: date  # its first day: the limit applies from this month on
    amount_minor: int | None  # None: removed from this month on; in the base currency


@dataclass(frozen=True)
class Bar:
    target: Target
    limit_minor: int  # the one in force this month
    spent_minor: int  # in the statement's base currency
    over_minor: int  # spent past the limit, 0 within it
    left_minor: int  # the limit not yet spent, 0 past it
    pace_minor: int | None  # None: not the current month
    rows: list[Row]  # behind spent, oldest first


def in_force(limits: Sequence[Limit], month: date) -> list[Limit]:
    """For each target, the latest limit set on or before `month`, unless it was removed."""
    latest: dict[Target, Limit] = {}
    for limit in sorted(limits, key=lambda limit: limit.month):
        if limit.month <= month:
            latest[limit.target] = limit
    return [limit for limit in latest.values() if limit.amount_minor is not None]


def rows_of(statement: Statement, target: Target) -> list[Row]:
    rows = [row for line in statement.expenses for row in line.rows]
    if target.line is not None:
        return [row for row in rows if row.item.line == target.line]
    return [row for row in rows if row.item.category_id == target.category_id]


def pace(limit_minor: int, month: date, today: date) -> int | None:
    """How much of the limit the month's elapsed days allow; None outside the current month."""
    if (today.year, today.month) != (month.year, month.month):
        return None
    days = calendar.monthrange(month.year, month.month)[1]
    share = Decimal(limit_minor) * today.day / days
    return int(share.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def bars(limits: Sequence[Limit], month: date, statement: Statement, today: date) -> list[Bar]:
    """A bar per limit in force in `month`."""
    result: list[Bar] = []
    for limit in in_force(limits, month):
        amount = limit.amount_minor
        if amount is None:  # in_force leaves removed limits out
            continue
        rows = rows_of(statement, limit.target)
        spent = sum(row.base_minor for row in rows)
        result.append(
            Bar(
                target=limit.target,
                limit_minor=amount,
                spent_minor=spent,
                over_minor=max(spent - amount, 0),
                left_minor=max(amount - spent, 0),
                pace_minor=pace(amount, month, today),
                rows=rows,
            )
        )
    return result
