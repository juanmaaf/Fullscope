"""Load a fund's values and postings, then apply core (ADR-0018)."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from fullscope.balances.models import Balance
from fullscope.funds.core import Position, position
from fullscope.journal.models import Entry, Posting


def position_of(
    db: Session, fund_id: int, on: date, without_entry_id: int | None = None
) -> Position | None:
    """The fund at the end of `on`; `without_entry_id`: an entry being replaced."""
    values = db.execute(
        select(Balance.date, Balance.amount_minor).where(Balance.account_id == fund_id)
    )
    rows = select(Entry.date, Posting.amount_minor).join(Entry).where(Entry.id != without_entry_id)
    postings = db.execute(rows.where(Posting.account_id == fund_id))
    unrealised = db.execute(rows.where(Posting.fund_account_id == fund_id))
    return position(
        [(day, minor) for day, minor in values],
        [(day, minor) for day, minor in postings],
        [(day, minor) for day, minor in unrealised],
        on,
    )
