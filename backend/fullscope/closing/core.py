"""The soft lock's rules, pure (ADR-0017).

Everything dated on or before `closed_through` is closed. A change that touches a closed date
goes through only when the user confirms it; nothing is ever refused outright.
"""

import calendar
from collections.abc import Iterable
from datetime import date


class ClosedMonth(Exception):
    """A change touches a closed date and wasn't confirmed: the API answers 409."""

    def __init__(self, closed_through: date) -> None:
        super().__init__(f"This changes a closed month (through {closed_through}).")
        self.closed_through = closed_through


def is_month_end(day: date) -> bool:
    return day.day == calendar.monthrange(day.year, day.month)[1]


def check_open(dates: Iterable[date], closed_through: date | None, confirmed: bool) -> None:
    """Raise ClosedMonth when any date is closed, unless the user confirmed the change."""
    if confirmed or closed_through is None:
        return
    if any(day <= closed_through for day in dates):
        raise ClosedMonth(closed_through)
