"""Match a fund operations file's buys with the cash rows that paid them, or with transfers
typed by hand (#204, ADR-0026)."""

from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from fullscope.accounts.core import FUNDS
from fullscope.accounts.models import Account
from fullscope.entries import service as entries
from fullscope.entries.core import Template
from fullscope.imports.inversis_funds import Operation
from fullscope.imports.match import Leg, by_name, words_named
from fullscope.imports.models import FundRowEntry, ImportBatch, ImportRow, StagedFundRow
from fullscope.journal.models import Entry


@dataclass(frozen=True)
class BuyMatch:
    """What an open buy can be confirmed with."""

    accounts: list[int]  # the fund accounts with its ISIN and currency
    pair: Leg | None  # the suggested one of `pairs`; None on a tie too
    pairs: list[Leg]  # open cash rows, and transfers to the fund that no other buy has
    typed: list[Leg]  # those of `pairs` typed by hand, without a cash row
    conflict: Leg | None  # the entry a matching cash row made instead, with or without pairs
    explained: list[Leg]  # as `conflict`, but transfers another open buy may take


def _funds(db: Session, currency: str, isin: str | None) -> list[Account]:
    """The funds and pension plans in the currency with the ISIN; None: those without one."""
    query = select(Account).where(
        Account.type.in_(FUNDS), Account.currency == currency, Account.isin == isin
    )
    return list(db.scalars(query.order_by(Account.name_key)))


def accounts_for(db: Session, currency: str, isin: str) -> list[Account]:
    """Where a buy can go: the accounts with its ISIN; if none has it, those without any."""
    return _funds(db, currency, isin) or _funds(db, currency, None)


def match_buys(db: Session, cash: Account) -> dict[int, BuyMatch]:
    """Every open buy paid from the cash account, by row id. Only suggests."""
    open_buys = (
        select(StagedFundRow)
        .join(ImportBatch)
        .where(
            ImportBatch.account_id == cash.id,
            StagedFundRow.kind == Operation.BUY,
            StagedFundRow.skipped.is_(False),
            ~StagedFundRow.links.any(),
        )
    )
    buys = {buy.id: buy for buy in db.scalars(open_buys)}
    made: dict[int, dict[int, Leg]] = defaultdict(dict)  # buy -> cash row -> its transfer
    typed: dict[int, dict[int, Leg]] = {}  # those of `made` typed by hand: see _typed
    free: dict[int, dict[int, Leg]] = defaultdict(dict)  # buy -> open cash row
    other: dict[int, dict[int, Leg]] = defaultdict(dict)  # buy -> cash row -> another entry
    named: dict[tuple[int, int], int] = {}
    for buy in buys.values():
        accounts = {account.id for account in accounts_for(db, cash.currency, buy.isin)}
        for row in _cash_rows(db, cash.id, buy):
            to = None if row.entry_id is None else _transfer_to(db, row.entry_id, cash.id, buy)
            found = free if row.entry_id is None else made if to in accounts else other
            text = f"{row.label} {row.extra}".strip()
            found[buy.id][row.id] = Leg(
                row.id if row.entry_id is None else None,
                row.entry_id,
                to or cash.id,
                cash.currency,
                row.date,
                row.amount_minor,
                text,
            )
            named[buy.id, row.id] = words_named(buy.fund, text)
        typed[buy.id] = _typed(db, cash, buy, accounts)
        made[buy.id] |= typed[buy.id]
        named |= {(buy.id, key): 0 for key in typed[buy.id]}  # no bank text to name the fund

    # A transfer already made to the fund first, then the open rows.
    pairs = by_name({(b, r): named[b, r] for b, rows in made.items() for r in rows})
    taken = set(pairs.values())
    waiting = {b for b, rows in made.items() if b in pairs or rows.keys() - taken}
    # An open row may be a typed transfer's own, so that transfer's buy still competes for it.
    competing = {b for b in free if b not in waiting or typed[b]}
    open_rows = by_name({(b, r): named[b, r] for b in competing for r in free[b]})
    pairs |= {b: r for b, r in open_rows.items() if b not in waiting}

    explained = {row_id for rows in made.values() for row_id in rows}  # as another open buy's
    matches: dict[int, BuyMatch] = {}
    for buy in buys.values():
        legs = made[buy.id] | free[buy.id]
        conflicts = [leg for row_id, leg in other[buy.id].items() if row_id not in explained]
        matches[buy.id] = BuyMatch(
            accounts=[account.id for account in _funds(db, cash.currency, buy.isin)],
            pair=legs[pairs[buy.id]] if buy.id in pairs else None,
            pairs=list(legs.values()),
            typed=list(typed[buy.id].values()),
            conflict=conflicts[0] if conflicts else None,
            explained=[leg for row_id, leg in other[buy.id].items() if row_id in explained],
        )
    return matches


def _cash_rows(db: Session, cash_id: int, buy: StagedFundRow) -> list[ImportRow]:
    """The same amount out on the buy's two dates, unless another buy has the row's entry."""
    with_fund_row = select(FundRowEntry).where(FundRowEntry.entry_id == ImportRow.entry_id)
    query = (
        select(ImportRow)
        .join(ImportBatch)
        .where(
            ImportBatch.account_id == cash_id,
            ImportRow.amount_minor == -buy.amount_minor,
            ImportRow.date == buy.operation_date,
            ImportRow.value_date == buy.settlement_date,
            ImportRow.skipped.is_(False),
            ~with_fund_row.exists(),
        )
        .order_by(ImportRow.id)
    )
    return list(db.scalars(query))


def _typed(db: Session, cash: Account, buy: StagedFundRow, accounts: set[int]) -> dict[int, Leg]:
    """The transfers of the buy's amount from the cash account to one of `accounts`, on its
    operation date, that no imported row is linked to. Keyed by the entry's id as a negative
    number: match_buys keys the others by cash row."""
    query = select(Entry).where(
        Entry.date == buy.operation_date,
        ~select(ImportRow).where(ImportRow.entry_id == Entry.id).exists(),
        ~select(FundRowEntry).where(FundRowEntry.entry_id == Entry.id).exists(),
    )
    return {
        -entry.id: Leg(None, entry.id, to, cash.currency, entry.date, -buy.amount_minor, None)
        for entry in db.scalars(query.order_by(Entry.id))
        if (to := _transfer_to(db, entry.id, cash.id, buy)) in accounts
    }


def _transfer_to(db: Session, entry_id: int, cash_id: int, buy: StagedFundRow) -> int | None:
    """The account the entry transfers the buy's amount to from the cash account; None for any
    other entry, such as a transfer whose amount was edited since."""
    entry = db.get_one(Entry, entry_id)
    if entry.template != Template.TRANSFER:
        return None
    form = entries.form_of_entry(entry)
    if form.account.id != cash_id or form.amount_minor != buy.amount_minor:
        return None
    return form.to_account.id if form.to_account else None
