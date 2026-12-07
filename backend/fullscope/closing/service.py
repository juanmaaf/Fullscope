"""Read and move the closed date; the check every guarded write calls (#139)."""

from collections.abc import Iterable
from datetime import date

from sqlalchemy.orm import Session

from fullscope.closing import core
from fullscope.closing.models import MonthClose
from fullscope.flags import service as flags
from fullscope.flags.core import Flag


class NotMonthEnd(ValueError):
    pass


class OpenFlags(Exception):
    """Closing forward is refused while gaps start on or before the new date."""

    def __init__(self, flags: list[tuple[Flag, str]]) -> None:
        super().__init__("Explain these gaps before closing the month.")
        self.flags = flags


def closed_through(db: Session) -> date | None:
    row = db.get(MonthClose, 1)
    return None if row is None else row.closed_through


def check_open(db: Session, dates: Iterable[date], confirmed: bool) -> None:
    """Raise core.ClosedMonth when a date is closed and the change wasn't confirmed."""
    core.check_open(dates, closed_through(db), confirmed)


def set_closed_through(db: Session, through: date | None) -> None:
    """Close through a month's last day, or move the date back (None reopens everything).

    Moving forward checks every flag up to the new date, so earlier open months count too;
    moving back is never refused.
    """
    if through is not None and not core.is_month_end(through):
        raise NotMonthEnd("Close through the last day of a month.")
    current = closed_through(db)
    if through is not None and (current is None or through > current):
        blocking = [(flag, c) for flag, c in flags.open_flags(db) if flag.start <= through]
        if blocking:
            raise OpenFlags(blocking)
    db.merge(MonthClose(id=1, closed_through=through))
    db.commit()
