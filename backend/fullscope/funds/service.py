"""Load a fund's values and postings, then apply core (ADR-0018)."""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from fullscope.accounts.core import FUNDS
from fullscope.accounts.models import Account
from fullscope.balances.models import Balance
from fullscope.funds.core import Converted, Position, in_base, position, total
from fullscope.journal.models import Entry, Posting
from fullscope.rates import service as rates_service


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
    entries_since: int  # of those, the ones its value adds to the latest recorded one
    converted: Converted | None  # in the base currency; None before one is chosen


@dataclass(frozen=True)
class Totals:
    base: str
    position: Position
    incomplete: list[str]  # currencies with no rate on or before the date: left out


def funds_on(db: Session, on: date) -> tuple[list[Fund], Totals | None]:
    """Every fund or pension plan with a value or an entry on or before `on`, by name, and
    their totals; None before the base currency is chosen."""
    base = rates_service.get_base(db)
    rates = rates_service.by_currency(db)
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
        entries = db.execute(
            select(Entry.id, Entry.date, func.max(Posting.account_id == account.id))
            .join(Posting)
            .where(
                Entry.date <= on,
                or_(Posting.account_id == account.id, Posting.fund_account_id == account.id),
            )
            .group_by(Entry.id)
            .order_by(Entry.date, Entry.id)
        ).all()
        # A set cost has no posting to the fund itself, so it doesn't change the value.
        since = [1 for _, day, moves in entries if moves and day > (value_date or date.min)]
        converted = in_base(held, account.currency, base, rates, on) if base else None
        entry_ids = [entry_id for entry_id, _, _ in entries]
        found.append(Fund(account, held, value_date, entry_ids, len(since), converted))
    if base is None:
        return found, None
    counted = [f.converted.position for f in found if f.converted and f.converted.position]
    left_out = {f.account.currency for f in found if f.converted and not f.converted.position}
    return found, Totals(base, total(counted), sorted(left_out))
