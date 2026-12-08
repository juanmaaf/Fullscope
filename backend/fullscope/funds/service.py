"""Load a fund's values and postings, then apply core (ADR-0018)."""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from fullscope.accounts.core import FUNDS
from fullscope.accounts.models import Account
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


@dataclass(frozen=True)
class Fund:
    account: Account
    position: Position
    value_date: date | None  # its latest value on or before the date
    entry_ids: list[int]  # the entries behind its cost: postings to it or to its 133


def funds_on(db: Session, on: date) -> list[Fund]:
    """Every fund or pension plan with a value or an entry on or before `on`, by name."""
    query = select(Account).where(Account.type.in_(FUNDS)).order_by(Account.name_key)
    accounts = db.scalars(query).all()
    found: list[Fund] = []
    for account in accounts:
        held = position_of(db, account.id, on)
        if held is None:
            continue
        value_date = db.scalar(
            select(Balance.date)
            .where(Balance.account_id == account.id, Balance.date <= on)
            .order_by(Balance.date.desc())
            .limit(1)
        )
        entry_ids = db.scalars(
            select(Entry.id)
            .distinct()
            .join(Posting)
            .where(
                Entry.date <= on,
                or_(Posting.account_id == account.id, Posting.fund_account_id == account.id),
            )
            .order_by(Entry.date, Entry.id)
        )
        found.append(Fund(account, held, value_date, list(entry_ids)))
    return found
