"""Upload a bank file into a batch of staged rows; list and show batches (ADR-0019).

The file is parsed in memory and never stored.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from fullscope.accounts.models import Account
from fullscope.balances.models import Balance
from fullscope.categories.models import Category
from fullscope.closing import service as month_close
from fullscope.entries import service as entries
from fullscope.entries.core import TRANSIT_TEMPLATES, AccountRef, Form, Template, check_form
from fullscope.imports.caixabank import CAIXABANK
from fullscope.imports.core import (
    InvalidImport,
    StagedRow,
    closing_balance,
    days_that_miss,
    form_for,
    normal_text,
    row_hashes,
    single_closings,
    to_minor,
)
from fullscope.imports.fund_buys import BuyMatch, accounts_for, match_buys
from fullscope.imports.fund_staging import new_rows
from fullscope.imports.inversis import INVERSIS
from fullscope.imports.inversis_funds import Operation
from fullscope.imports.match import Leg, match, pairs_for
from fullscope.imports.models import FundRowEntry, ImportBatch, ImportRow, StagedFundRow
from fullscope.imports.read import read
from fullscope.imports.revolut import REVOLUT
from fullscope.imports.suggest import CategoryRef, Last, Rule, Suggestion, suggest
from fullscope.journal.chart import CATEGORY_PARENTS, Kind
from fullscope.journal.core import InvalidEntry
from fullscope.journal.models import Entry
from fullscope.money.currencies import MINOR_UNITS
from fullscope.rules.service import list_rules

SOURCES = {"caixabank": CAIXABANK, "inversis": INVERSIS, "revolut": REVOLUT}
FUND_SOURCE = "inversis_funds"  # its rows are fund rows (ADR-0025)


class NotFound(Exception):
    pass


@dataclass(frozen=True)
class Upload:
    batch: ImportBatch | None  # None when the file has nothing new
    new: int
    already_imported: int
    conflicts: int
    changed: Sequence[str] = ()  # fund order numbers imported before with other content


def _account(db: Session, account_id: int) -> Account:
    account = db.get(Account, account_id)
    if account is None:
        raise NotFound("No such account.")
    return account


def _staged(data: bytes, source: str, currency: str) -> list[StagedRow]:
    """The file's rows in the account's minor units. Raises InvalidFile or InvalidImport."""
    statement = read(data, SOURCES[source])
    if statement.currency not in ("", currency):
        if statement.currency not in MINOR_UNITS:
            raise InvalidImport("The file's currency isn't a known currency code.")
        raise InvalidImport(f"The file is in {statement.currency}, the account in {currency}.")
    units = MINOR_UNITS[currency]
    return [
        StagedRow(
            row.date,
            row.value_date,
            row.label,
            row.extra,
            to_minor(row.amount, units),
            to_minor(row.balance, units),
        )
        for row in statement.rows
    ]


def upload(db: Session, account_id: int, source: str, data: bytes) -> Upload:
    account = _account(db, account_id)
    if source == FUND_SOURCE:
        return _upload_funds(db, account, data)
    rows = _staged(data, source, account.currency)
    hashes = row_hashes(account_id, rows)
    known = set(db.scalars(select(ImportRow.hash).where(ImportRow.hash.in_(hashes))))
    new = [(row, digest) for row, digest in zip(rows, hashes, strict=True) if digest not in known]
    if not new:
        return Upload(None, 0, len(rows), 0)

    # Near matches: earlier rows of this account with the same date, amount and label, that
    # this file doesn't already match exactly (a second identical purchase is no conflict).
    earlier = db.scalars(
        select(ImportRow)
        .join(ImportBatch)
        .where(
            ImportBatch.account_id == account_id,
            ImportRow.date.between(rows[0].date, rows[-1].date),
            ImportRow.hash.not_in(known),
        )
        .order_by(ImportRow.id)
    )
    near: dict[tuple[object, ...], int] = {}
    for row in earlier:
        near.setdefault((row.date, row.amount_minor, row.label), row.id)

    batch = ImportBatch(
        account_id=account_id,
        source=source,
        first_date=rows[0].date,
        last_date=rows[-1].date,
        balance_misses=[day.isoformat() for day in days_that_miss(rows)],
        closing_balance_minor=closing_balance(rows),
        balance_offers=_offers(db, account_id, rows),
        created_at=datetime.now(UTC),
    )
    for position, (row, digest) in enumerate(new):
        batch.rows.append(
            ImportRow(
                position=position,
                date=row.date,
                value_date=row.value_date,
                label=row.label,
                extra=row.extra,
                amount_minor=row.amount_minor,
                balance_minor=row.balance_minor,
                hash=digest,
                conflict_with_id=near.get((row.date, row.amount_minor, row.label)),
            )
        )
    db.add(batch)
    db.commit()
    conflicts = sum(row.conflict_with_id is not None for row in batch.rows)
    return Upload(batch, len(new), len(rows) - len(new), conflicts)


def _upload_funds(db: Session, account: Account, data: bytes) -> Upload:
    rows, new, changed = new_rows(db, account, data)
    known = len(rows) - len(new) - len(changed)
    if not new:
        return Upload(None, 0, known, 0, changed)
    days = [row.operation_date for row in rows]
    batch = ImportBatch(
        account_id=account.id,
        source=FUND_SOURCE,
        first_date=min(days),
        last_date=max(days),
        balance_misses=[],
        created_at=datetime.now(UTC),
        fund_rows=new,
    )
    db.add(batch)
    db.commit()
    return Upload(batch, len(new), known, 0, changed)


def _offers(db: Session, account_id: int, rows: Sequence[StagedRow]) -> list[dict[str, Any]]:
    """The file's balance on each day but the last where the user recorded another (#180).

    Only days with a single possible closing: a miss or a choice offers nothing. The last day
    is the closing-balance step's.
    """
    closings = single_closings(rows)
    closings.pop(rows[-1].date, None)
    recorded = db.scalars(
        select(Balance)
        .where(Balance.account_id == account_id, Balance.date.in_(closings))
        .order_by(Balance.date)
    )
    return [
        {
            "date": balance.date.isoformat(),
            "recorded_minor": balance.amount_minor,
            "file_minor": closings[balance.date],
            "status": "open",
        }
        for balance in recorded
        if balance.amount_minor != closings[balance.date]
    ]


def _balance_on(db: Session, account_id: int, on: date) -> Balance | None:
    return db.scalar(select(Balance).where(Balance.account_id == account_id, Balance.date == on))


def answer_offer(
    db: Session, batch_id: int, on: date, accept: bool, confirmed: bool = False
) -> None:
    """Accepting sets the day's balance to the file's; declining changes no figure (#180)."""
    batch = get_batch(db, batch_id)
    offers = [dict(offer) for offer in batch.balance_offers]
    offer = next((o for o in offers if o["date"] == on.isoformat()), None)
    if offer is None:
        raise NotFound("No such balance offer.")
    if offer["status"] != "open":
        raise InvalidImport("This balance offer is already answered.")
    if accept:
        month_close.check_open(db, [on], confirmed)  # #139
        balance = _balance_on(db, batch.account_id, on)
        if balance is None or balance.amount_minor != offer["recorded_minor"]:
            raise InvalidImport("The balance on that day changed since the import.")
        balance.amount_minor = offer["file_minor"]
    offer["status"] = "accepted" if accept else "declined"
    batch.balance_offers = offers  # a new list: SQLAlchemy doesn't see changes inside JSON
    db.commit()


def currency_of(db: Session, batch: ImportBatch) -> str:
    return _account(db, batch.account_id).currency


def list_batches(db: Session) -> list[ImportBatch]:
    return list(db.scalars(select(ImportBatch).order_by(ImportBatch.id.desc())))


def get_batch(db: Session, batch_id: int) -> ImportBatch:
    batch = db.get(ImportBatch, batch_id)
    if batch is None:
        raise NotFound("No such import.")
    return batch


# Review and confirm (#135)


@dataclass(frozen=True)
class Choice:
    """What the user picked for a staged row."""

    row_id: int
    template: Template
    category_id: int | None = None
    to_account_id: int | None = None
    # A transfer's other leg (#137): an open row of another import, or a transfer entry.
    # A buy's: the cash row that paid it, or a transfer already recorded (ADR-0026).
    pair_row_id: int | None = None
    pair_entry_id: int | None = None
    split: entries.SplitDraft | None = None


class BalanceConflict(Exception):
    """A different balance is already recorded on the import's last date."""

    def __init__(self, yours_minor: int, file_minor: int) -> None:
        super().__init__("A different balance is already recorded on that date.")
        self.yours_minor, self.file_minor = yours_minor, file_minor


class PairExists(Exception):
    """Buys that would add an entry while another payment may be the same one: ask first."""

    def __init__(self, row_ids: list[int]) -> None:
        super().__init__("A cash row or a transfer may already hold this buy.")
        self.row_ids = row_ids


def _ref(db: Session, account_id: int) -> AccountRef:
    return AccountRef(account_id, _account(db, account_id).currency)


def _rows(batch: ImportBatch, row_ids: Sequence[int]) -> list[ImportRow]:
    return _pick(batch.rows, row_ids)


def _pick[R: (ImportRow, StagedFundRow)](rows: Sequence[R], row_ids: Sequence[int]) -> list[R]:
    by_id = {row.id: row for row in rows}
    if len(set(row_ids)) != len(row_ids):
        raise InvalidImport("A row is listed twice.")
    missing = next((row_id for row_id in row_ids if row_id not in by_id), None)
    if missing is not None:
        raise InvalidImport(f"Row {missing} is not in this import.")
    return [by_id[row_id] for row_id in row_ids]


def _open(row: ImportRow) -> None:
    if row.entry_id is not None or row.skipped:
        raise InvalidImport(f"Row {row.id} is already confirmed or skipped.")


def confirm(
    db: Session,
    batch_id: int,
    choices: Sequence[Choice],
    confirmed: bool = False,
    alone: bool = False,
) -> ImportBatch:
    """Each chosen row becomes an entry on its operation date.

    All or none: on an error nothing is committed, and the request's session rolls back. A
    new entry dated in a closed month, or the other row of a pair, needs the user's
    confirmation (#139); linking to an existing entry changes no figure. `alone`: the user
    agreed to confirm buys without the cash rows or transfers that match them.
    """
    batch = get_batch(db, batch_id)
    if batch.source == FUND_SOURCE:
        month_close.check_open(db, _confirm_buys(db, batch, choices, alone), confirmed)
        db.commit()
        return batch
    account = _ref(db, batch.account_id)
    rows = _rows(batch, [choice.row_id for choice in choices])
    touched: list[date] = []
    for row, choice in zip(rows, choices, strict=True):
        _open(row)
        try:
            if choice.pair_entry_id is not None:
                _link(db, row, account, choice)
                continue
            to = None if choice.to_account_id is None else _ref(db, choice.to_account_id)
            form = form_for(row.amount_minor, account, choice.template, choice.category_id, to)
            form = entries.with_split(db, form, choice.split)
            check_form(form)
            entries.check_category(db, form)
            entries.check_people(db, form)
            pair = _pair_row(db, row, choice)
            touched += [row.date] if pair is None else [row.date, pair.date]
            if pair is not None and pair.date != row.date:
                _in_transit(db, form, row, pair)
                continue
            entry = entries.add_entry(db, form, row.date)
        except (InvalidImport, InvalidEntry, NotFound) as e:
            raise InvalidImport(f"Row {row.id}: {e}") from e
        db.flush()  # gives the entry its id
        row.entry_id, row.linked = entry.id, False
        if pair is not None:
            pair.entry_id, pair.linked = entry.id, True
    month_close.check_open(db, touched, confirmed)
    db.commit()
    return batch


def _confirm_buys(
    db: Session, batch: ImportBatch, choices: Sequence[Choice], alone: bool
) -> list[date]:
    """Each chosen buy becomes a transfer to its fund on the operation date, or links to one
    already recorded (ADR-0026). Oldest first. Returns the new entries' dates."""
    cash = _account(db, batch.account_id)
    rows = _pick(batch.fund_rows, [choice.row_id for choice in choices])
    matches = match_buys(db, cash)
    touched: list[date] = []
    created: list[tuple[int, Leg | None]] = []  # each buy with a new entry, and its cash row
    taken: set[Leg] = set()
    chosen = zip(rows, choices, strict=True)
    for row, choice in sorted(chosen, key=lambda c: (c[0].operation_date, c[0].position)):
        try:
            fund = _fund_for(db, row, choice, cash.currency)
            pair = _buy_pair(matches[row.id], choice, fund.id)
            if pair in taken:
                raise InvalidImport("The row or entry to pair with is taken by another buy.")
            if pair is not None and pair.entry_id is not None:
                row.links.append(FundRowEntry(entry_id=pair.entry_id, linked=True))
                taken.add(pair)
                continue
            to = AccountRef(fund.id, fund.currency)
            form = form_for(-row.amount_minor, _ref(db, cash.id), choice.template, None, to)
            check_form(form)
        except (InvalidImport, InvalidEntry) as e:
            raise InvalidImport(f"Row {row.id}: {e}") from e
        entry = entries.add_entry(db, form, row.operation_date)
        db.flush()  # gives the entry its id
        row.links.append(FundRowEntry(entry_id=entry.id, linked=False))
        touched.append(row.operation_date)
        created.append((row.id, pair))
        if pair is not None:
            paid = db.get_one(ImportRow, pair.row_id)
            paid.entry_id, paid.linked = entry.id, True
            taken.add(pair)
    ask: list[int] = []
    for row_id, pair in created:
        match = matches[row_id]
        # A typed transfer and the cash row the buy took are probably one payment.
        same = match.typed if pair is not None else [*match.pairs, *match.explained]
        if not alone and set(same) - taken:
            ask.append(row_id)
        elif pair is None and match.conflict is not None:  # `alone` never overrides it
            raise InvalidImport(
                f"Row {row_id}: Its cash row is recorded as something else: fix that entry first."
            )
    if ask:
        raise PairExists(ask)
    return touched


def _fund_for(db: Session, row: StagedFundRow, choice: Choice, currency: str) -> Account:
    """The account an open buy goes to. One without an ISIN gets the buy's."""
    if not row.to_review:
        raise InvalidImport("Already confirmed or skipped.")
    if row.kind != Operation.BUY:
        raise InvalidImport("Only buys can be confirmed.")
    if choice.template != Template.TRANSFER or choice.category_id is not None or choice.split:
        raise InvalidImport("A buy is a transfer to its fund.")
    account = next(
        (a for a in accounts_for(db, currency, row.isin) if a.id == choice.to_account_id), None
    )
    if account is None:
        raise InvalidImport("Choose the account with this ISIN; if none has it, one without any.")
    account.isin = row.isin
    return account


def _buy_pair(match: BuyMatch, choice: Choice, fund_id: int) -> Leg | None:
    """The cash row or entry `choice` pairs the buy with, checked; None: the buy alone."""
    chosen = (choice.pair_row_id, choice.pair_entry_id)
    if chosen == (None, None):
        return None
    pair = next((leg for leg in match.pairs if (leg.row_id, leg.entry_id) == chosen), None)
    if pair is None:
        raise InvalidImport("The row or entry to pair with doesn't match this buy.")
    if pair.entry_id is not None and pair.account_id != fund_id:
        raise InvalidImport("The transfer to pair with goes to another account.")
    return pair


def buy_matches(db: Session, batch: ImportBatch) -> dict[int, BuyMatch]:
    """What each open buy of the batch can be confirmed with, worked out now (never stored)."""
    return match_buys(db, _account(db, batch.account_id)) if batch.source == FUND_SOURCE else {}


def _in_transit(db: Session, form: Form, row: ImportRow, pair: ImportRow) -> None:
    """A transfer between rows on different days: two entries through money in transit, one
    on each row's date, each linked to its row (#138). The later half links to the earlier."""
    sent, received = (row, pair) if row.amount_minor < 0 else (pair, row)
    to = form.to_account
    if to is None:  # form_for always sets it for a transfer
        raise InvalidImport("Choose the account the money goes to.")
    out = entries.add_entry(
        db, Form(Template.TRANSIT_OUT, form.account, form.amount_minor), sent.date
    )
    into = entries.add_entry(db, Form(Template.TRANSIT_IN, to, form.amount_minor), received.date)
    db.flush()  # gives the entries their ids
    earlier, later = (out, into) if sent.date < received.date else (into, out)
    later.transit_of_id = earlier.id
    sent.entry_id, received.entry_id = out.id, into.id
    row.linked, pair.linked = False, True


def _check_pair(choice: Choice) -> None:
    if choice.template != Template.TRANSFER:
        raise InvalidImport("Only a transfer pairs with another row or entry.")
    if choice.pair_row_id is not None and choice.pair_entry_id is not None:
        raise InvalidImport("Pair with a row or an entry, not both.")


def _pair_row(db: Session, row: ImportRow, choice: Choice) -> ImportRow | None:
    """The open row of another import that `choice` pairs with, checked."""
    if choice.pair_row_id is None:
        return None
    _check_pair(choice)
    pair = db.get(ImportRow, choice.pair_row_id)
    if pair is None:
        raise InvalidImport("No such row to pair with.")
    if pair.entry_id is not None or pair.skipped:
        raise InvalidImport("The row to pair with is already confirmed or skipped.")
    if db.get_one(ImportBatch, pair.batch_id).account_id != choice.to_account_id:
        raise InvalidImport("The row to pair with isn't in the transfer's other account.")
    if pair.amount_minor != -row.amount_minor:
        raise InvalidImport("The row to pair with doesn't move the opposite amount.")
    return pair


def _link(db: Session, row: ImportRow, account: AccountRef, choice: Choice) -> None:
    """Link the row to the transfer entry it is the other leg of: no new entry."""
    _check_pair(choice)
    entry = db.get(Entry, choice.pair_entry_id)
    if entry is None or entry.template != Template.TRANSFER:
        raise InvalidImport("No such transfer to pair with.")
    form = entries.form_of_entry(entry)
    to = form.to_account
    if to is None or form.to_amount_minor is not None:
        raise InvalidImport("The transfer to pair with is across currencies.")
    moves = {form.account.id: -form.amount_minor, to.id: form.amount_minor}
    if (
        moves.get(account.id) != row.amount_minor
        or choice.to_account_id == account.id
        or choice.to_account_id not in moves
    ):
        raise InvalidImport("The transfer to pair with doesn't move this row's amount.")
    if account.id in _linked_accounts(db, entry.id):
        raise InvalidImport("The transfer to pair with already has a row in this account.")
    row.entry_id, row.linked = entry.id, True


def _linked_accounts(db: Session, entry_id: int) -> set[int]:
    """The accounts whose imported rows already link to the entry."""
    return set(
        db.scalars(
            select(ImportBatch.account_id).join(ImportRow).where(ImportRow.entry_id == entry_id)
        )
    )


def skip(db: Session, batch_id: int, row_ids: Sequence[int], skipped: bool) -> ImportBatch:
    """Skip rows that shouldn't become entries, or bring them back."""
    batch = get_batch(db, batch_id)
    if batch.source == FUND_SOURCE:
        for row in _pick(batch.fund_rows, row_ids):
            if row.links:
                raise InvalidImport(f"Row {row.id} is already confirmed.")
            row.skipped = skipped
    else:
        for row in _rows(batch, row_ids):
            if row.entry_id is not None:
                raise InvalidImport(f"Row {row.id} is already confirmed.")
            row.skipped = skipped
    db.commit()
    return batch


def record_closing_balance(
    db: Session, batch_id: int, replace: bool, confirmed: bool = False
) -> Balance:
    """The file's last balance becomes the account's balance on the import's last date."""
    batch = get_batch(db, batch_id)
    closing = batch.closing_balance_minor
    if closing is None:
        raise InvalidImport(
            "This file's closing balance isn't clear from its last day: enter it by hand."
        )
    on = batch.last_date
    month_close.check_open(db, [on], confirmed)  # #139
    balance = db.scalar(
        select(Balance).where(Balance.account_id == batch.account_id, Balance.date == on)
    )
    if balance is None:
        balance = Balance(
            account_id=batch.account_id, date=on, amount_minor=closing, created_at=datetime.now(UTC)
        )
        db.add(balance)
        db.flush()
        batch.balance_id = balance.id
    elif balance.amount_minor != closing:
        if not replace:
            raise BalanceConflict(balance.amount_minor, closing)
        balance.amount_minor = closing
        # Created by another import: now this one's, so undoing that one keeps it.
        owner = db.scalar(select(ImportBatch).where(ImportBatch.balance_id == balance.id))
        if owner is not None:
            owner.balance_id = None
            batch.balance_id = balance.id
    db.commit()
    return balance


def undo(db: Session, batch_id: int, confirmed: bool = False) -> None:
    """Delete the batch with the entries its rows created and the balance record it created,
    and put back the amounts its accepted balance offers replaced (#180).

    An entry a row only linked to stays (#137). An entry another import's row still links to
    stays too, and that row takes it over, so undoing that import later removes it; cash and
    fund rows count alike (ADR-0025). The two
    halves of money in transit are the exception: both go (#138). Any of these dated in a
    closed month needs the user's confirmation (#139).
    """
    batch = get_batch(db, batch_id)
    month_close.check_open(db, _undo_dates(db, batch), confirmed)
    for row in batch.rows:
        if row.entry_id is None:
            continue
        entry = db.get_one(Entry, row.entry_id)
        if entry.template in TRANSIT_TEMPLATES:
            # Both halves go, whichever import confirmed them; the other row reopens (#138).
            entries.delete_halves(db, entry)
            continue
        if not row.linked:
            _release(db, batch, row.entry_id)
    created = {link.entry_id for row in batch.fund_rows for link in row.links if not link.linked}
    for row in batch.fund_rows:
        row.links.clear()
    db.flush()  # before the entries go: the database deletes an entry's links with it
    for entry_id in created:
        _release(db, batch, entry_id)
    if batch.balance_id is not None:
        db.delete(db.get_one(Balance, batch.balance_id))
    for offer in _accepted(batch):
        # Put back the user's amount, unless they changed the balance since (#180).
        balance = _balance_on(db, batch.account_id, date.fromisoformat(offer["date"]))
        if balance is not None and balance.amount_minor == offer["file_minor"]:
            balance.amount_minor = offer["recorded_minor"]
    db.delete(batch)
    db.commit()


def _release(db: Session, batch: ImportBatch, entry_id: int) -> None:
    """Another import's rows that link to the entry take it over; with none, it is deleted."""
    cash_rows = select(ImportRow).where(
        ImportRow.entry_id == entry_id, ImportRow.batch_id != batch.id
    )
    fund_links = (
        select(FundRowEntry)
        .join(StagedFundRow)
        .where(FundRowEntry.entry_id == entry_id, StagedFundRow.batch_id != batch.id)
    )
    others = [*db.scalars(cash_rows), *db.scalars(fund_links)]
    for other in others:
        other.linked = False
    if not others:
        db.delete(db.get_one(Entry, entry_id))


def _accepted(batch: ImportBatch) -> list[dict[str, Any]]:
    return [offer for offer in batch.balance_offers if offer["status"] == "accepted"]


def _undo_dates(db: Session, batch: ImportBatch) -> list[date]:
    """The dates undo may change: each entry a row links to (both halves of money in transit),
    the balance the import recorded, and the balances it set from the file (#180)."""
    dates = [date.fromisoformat(offer["date"]) for offer in _accepted(batch)]
    for row in batch.rows:
        if row.entry_id is not None:
            entry = db.get_one(Entry, row.entry_id)
            dates += [half.date for half in entries.halves(db, entry)]
    for row in batch.fund_rows:
        dates += [db.get_one(Entry, link.entry_id).date for link in row.links]
    if batch.balance_id is not None:
        dates.append(db.get_one(Balance, batch.balance_id).date)
    return dates


def bank_texts(db: Session, entry_id: int) -> list[tuple[str, str]]:
    """The bank's label and extra text of each imported row linked to the entry: two for an
    own transfer imported on both sides (#137)."""
    query = select(ImportRow).where(ImportRow.entry_id == entry_id).order_by(ImportRow.id)
    return [(row.label, row.extra) for row in db.scalars(query)]


# Suggestions (#136)


@dataclass(frozen=True)
class Suggestions:
    by_row: dict[int, Suggestion | None]  # each open row of the batch
    ties: set[int]  # rows that match more than one leg: the user chooses (#137)


def suggestions(db: Session, batch: ImportBatch) -> Suggestions:
    """A suggestion for each open row of the batch, worked out now (never stored).

    A matched own transfer comes first (#137); otherwise suggest.suggest, except on a tie.
    """
    categories = {c.id: c for c in db.scalars(select(Category))}

    def ref(category_id: int | None) -> CategoryRef | None:
        category = categories.get(category_id) if category_id is not None else None
        if category is None or category.hidden:
            return None
        return CategoryRef(category.id, CATEGORY_PARENTS[category.parent_code] == Kind.EXPENSE)

    rules = [
        Rule(rule.id, rule.text, category)
        for rule in list_rules(db)
        if (category := ref(rule.category_id)) is not None
    ]
    built_in = {
        c.default_key: category
        for c in categories.values()
        if c.default_key is not None and (category := ref(c.id)) is not None
    }
    last = _last_times(db, batch.account_id, ref)
    matches = match(_legs(db))
    paired = {a.row_id: b for a, b in matches.pairs.items() if a.row_id is not None}
    ties = {leg.row_id for leg in matches.ties if leg.row_id is not None}
    by_row: dict[int, Suggestion | None] = {}
    for row in batch.rows:
        if row.entry_id is not None or row.skipped:
            continue
        pair = paired.get(row.id)
        if pair is not None:
            by_row[row.id] = Suggestion(
                Template.TRANSFER, None, pair.account_id, "transfer_match", None, None, pair
            )
        elif row.id not in ties:
            by_row[row.id] = suggest(
                row.label,
                row.extra,
                row.amount_minor,
                rules,
                built_in,
                last.get(normal_text(row.label)),
            )
        else:
            by_row[row.id] = None
    return Suggestions(by_row, ties & by_row.keys())


def _last_times(
    db: Session, account_id: int, ref: Callable[[int | None], CategoryRef | None]
) -> dict[str, Last]:
    """For each label (spacing ignored), the latest confirmed row of the account's imports."""
    confirmed = list(
        db.scalars(
            select(ImportRow)
            .join(ImportBatch)
            .where(ImportBatch.account_id == account_id, ImportRow.entry_id.is_not(None))
            .order_by(ImportRow.date, ImportRow.id)
        )
    )
    entry_ids = [row.entry_id for row in confirmed if row.entry_id is not None]
    entries_by_id = {
        entry.id: entry
        for entry in db.scalars(
            select(Entry).where(Entry.id.in_(entry_ids)).options(selectinload(Entry.postings))
        )
    }
    last: dict[str, Last] = {}
    for row in confirmed:  # oldest first: a later row replaces an earlier one
        entry = entries_by_id.get(row.entry_id) if row.entry_id is not None else None
        if entry is None:
            continue
        form = entries.form_of_entry(entry)
        template, other = form.template, None
        if form.template == Template.TRANSFER and form.to_account is not None:
            mine = form.account.id == account_id
            other = form.to_account.id if mine else form.account.id
        elif form.template in TRANSIT_TEMPLATES:  # suggested as the transfer it is (#138)
            halves = entries.halves(db, entry)
            sides = {entries.form_of_entry(half).account.id for half in halves} - {account_id}
            template, other = Template.TRANSFER, next(iter(sides), None)
        last[normal_text(row.label)] = Last(template, ref(form.category_id), other)
    return last


# Own transfers (#137)


def _legs(db: Session) -> list[Leg]:
    """Every open imported row, and the free sides of each same-currency transfer entry."""
    currency = {account.id: account.currency for account in db.scalars(select(Account))}
    open_rows = (
        select(ImportRow, ImportBatch.account_id)
        .join(ImportBatch)
        .where(ImportRow.entry_id.is_(None), ImportRow.skipped.is_(False))
    )
    legs = [
        Leg(row.id, None, account_id, currency[account_id], row.date, row.amount_minor, row.label)
        for row, account_id in db.execute(open_rows)
    ]
    linked_rows = (
        select(ImportRow.entry_id, ImportBatch.account_id, ImportRow.label)
        .join(ImportBatch)
        .where(ImportRow.entry_id.is_not(None))
    )
    linked: dict[int | None, dict[int, str]] = {}  # entry -> account -> its row's label
    for entry_id, account_id, label in db.execute(linked_rows):
        linked.setdefault(entry_id, {})[account_id] = label
    transfers = (
        select(Entry)
        .where(Entry.template == Template.TRANSFER)
        .options(selectinload(Entry.postings))
    )
    for entry in db.scalars(transfers):
        form = entries.form_of_entry(entry)
        source, target, amount = form.account, form.to_account, form.amount_minor
        if target is None or form.to_amount_minor is not None:
            continue  # across currencies: imports refuse those (#135)
        sides = linked.get(entry.id, {})
        label = next(iter(sides.values()), None)
        # A row can still link on a free side; its pair is the entry's other side.
        if target.id not in sides:
            legs.append(
                Leg(
                    None,
                    entry.id,
                    source.id,
                    source.currency,
                    entry.date,
                    -amount,
                    label,
                    target.id,
                )
            )
        if source.id not in sides:
            legs.append(
                Leg(
                    None, entry.id, target.id, target.currency, entry.date, amount, label, source.id
                )
            )
    return legs


def pairs(db: Session, batch_id: int, row_id: int) -> list[Leg]:
    """What an open row can be paired with by hand: any date, nearest first."""
    [row] = _rows(get_batch(db, batch_id), [row_id])
    _open(row)
    legs = _legs(db)
    return pairs_for(next(leg for leg in legs if leg.row_id == row.id), legs)
