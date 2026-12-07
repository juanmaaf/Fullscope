"""Set budget limits and work out a month's bars (ADR-0023)."""

import calendar
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from fullscope.balances.core import InvalidAmount, parse_amount
from fullscope.budgets import core
from fullscope.budgets.models import BudgetLimit
from fullscope.categories.models import Category
from fullscope.journal.chart import CATEGORY_PARENTS, Kind
from fullscope.money.currencies import MINOR_UNITS
from fullscope.rates import service as rates_service
from fullscope.statement import service as statement
from fullscope.statement.service import CASH_SPENDING, NoBaseCurrency

# What a limit can be set on, besides an expense category: PGC 6 parents and cash spending.
# Income tax withheld (6300) and vehicle depreciation (681) can't be spent less of.
LINES = frozenset(
    {code for code, kind in CATEGORY_PARENTS.items() if kind == Kind.EXPENSE} | {CASH_SPENDING}
)


class InvalidLimit(ValueError):
    pass


def base(db: Session) -> str:
    """Limits are in it; it never changes once set (rates.service.set_base)."""
    found = rates_service.get_base(db)
    if found is None:
        raise NoBaseCurrency("Choose the currency for totals first.")
    return found


def check_limit(db: Session, target: core.Target, amount: str | None, base: str) -> int | None:
    """The amount in minor units of `base`, once the target and amount are checked; None
    for a removal. Restoring a backup checks with it too (transfer.service)."""
    if (target.category_id is None) == (target.line is None):
        raise InvalidLimit("Choose a category or a line, not both.")
    if target.line is not None and target.line not in LINES:
        raise InvalidLimit("A limit goes on an expense line or on cash spending.")
    if target.category_id is not None:
        category = db.get(Category, target.category_id)
        if category is None:
            raise InvalidLimit("No such category.")
        if CATEGORY_PARENTS[category.parent_code] != Kind.EXPENSE:
            raise InvalidLimit("A limit goes on an expense category.")
    if amount is None:
        return None
    try:
        minor = parse_amount(amount, MINOR_UNITS[base])
    except InvalidAmount as e:
        raise InvalidLimit(str(e)) from e
    if minor <= 0:
        raise InvalidLimit("A limit is more than 0.")
    return minor


def set_limit(db: Session, target: core.Target, month: date, amount: str | None) -> BudgetLimit:
    """The limit from `month` on, in the base currency; None removes it from `month` on."""
    minor = check_limit(db, target, amount, base(db))
    month = month.replace(day=1)
    limit = db.scalar(
        select(BudgetLimit).where(
            BudgetLimit.category_id.is_(None)
            if target.category_id is None
            else BudgetLimit.category_id == target.category_id,
            BudgetLimit.line.is_(None) if target.line is None else BudgetLimit.line == target.line,
            BudgetLimit.month == month,
        )
    )
    if limit is None:
        limit = BudgetLimit(category_id=target.category_id, line=target.line, month=month)
        db.add(limit)
    limit.amount_minor = minor
    db.commit()
    return limit


def list_limits(db: Session) -> list[BudgetLimit]:
    """Every limit and removal, by target, then month."""
    return list(
        db.scalars(
            select(BudgetLimit).order_by(
                BudgetLimit.category_id, BudgetLimit.line, BudgetLimit.month
            )
        )
    )


def _limit(row: BudgetLimit) -> core.Limit:
    return core.Limit(core.Target(row.category_id, row.line), row.month, row.amount_minor)


def month_bars(db: Session, month: date, today: date) -> tuple[core.Statement, list[core.Bar]]:
    """`month` is its first day; `today` decides the pace (the browser's date)."""
    end = month.replace(day=calendar.monthrange(month.year, month.month)[1])
    result = statement.month(db, month, end)
    limits = [_limit(row) for row in list_limits(db)]
    return result, core.bars(limits, month, result, today)
