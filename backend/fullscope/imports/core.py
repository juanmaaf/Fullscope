"""Staging an import: exact minor units, row identity, the per-day balance check (ADR-0019)."""

from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from hashlib import sha256
from itertools import groupby

from fullscope.balances.core import MAX_MINOR
from fullscope.entries.core import AccountRef, Form, Template

# A file has fewer identical rows than this; past it, a stored hash is not this row's.
MAX_REPEAT = 100_000


class InvalidImport(ValueError):
    pass


@dataclass(frozen=True)
class StagedRow:
    """A file row in minor units of the account's currency (ADR-0004)."""

    date: date
    value_date: date
    label: str  # masked by the reader
    extra: str
    amount_minor: int
    balance_minor: int


def to_minor(amount: Decimal, minor_units: int) -> int:
    """Exact: more decimals than the currency has are refused, never rounded."""
    scaled = amount.scaleb(minor_units)
    if scaled != scaled.to_integral_value():
        raise InvalidImport(f"The file has amounts with more than {minor_units} decimals.")
    if abs(scaled) > MAX_MINOR:
        raise InvalidImport("The file has an amount too large.")
    return int(scaled)


_MONEY_IN = {Template.INCOME, Template.REFUND}
_MONEY_OUT = {Template.EXPENSE, Template.SPLIT}


def form_for(
    amount_minor: int,
    account: AccountRef,
    template: Template,
    category_id: int | None = None,
    to: AccountRef | None = None,
) -> Form:
    """The entry form for a staged row of `account`; check_form still applies (#135).

    The row's sign must fit the template. A transfer goes out to `to` when the row is
    negative, and comes in from it when positive.
    """
    if amount_minor == 0:
        raise InvalidImport("A row of 0 can't become an entry.")
    # Adjustments and money in transit are made elsewhere, never chosen for a row (#138).
    if template not in _MONEY_IN | _MONEY_OUT | {Template.TRANSFER}:
        raise InvalidImport(f"A row can't become an entry of kind {template}.")
    money_in = amount_minor > 0
    if (template in _MONEY_IN and not money_in) or (template in _MONEY_OUT and money_in):
        side = "money in" if money_in else "money out"
        raise InvalidImport(f"This row is {side}: choose another kind of entry.")
    if template == Template.TRANSFER:
        if to is None or to.currency != account.currency:
            raise InvalidImport("Choose an account in the same currency to transfer with.")
        source, target = (to, account) if money_in else (account, to)
        return Form(template, source, abs(amount_minor), None, target)
    return Form(template, account, abs(amount_minor), category_id)


def normal_text(text: str) -> str:
    return " ".join(text.split())


def row_hash(account_id: int, row: StagedRow, repeat: int) -> str:
    """`repeat`: how many identical rows came before this one in its file."""
    key = (
        account_id,
        row.date.isoformat(),
        row.value_date.isoformat(),
        normal_text(row.label),
        normal_text(row.extra),
        row.amount_minor,
        row.balance_minor,
        repeat,
    )
    return sha256("\x1f".join(map(str, key)).encode()).hexdigest()


def row_hashes(account_id: int, rows: Sequence[StagedRow]) -> list[str]:
    """One hash per row; identical rows in one file are told apart by a counter."""
    seen: Counter[StagedRow] = Counter()
    hashes: list[str] = []
    for row in rows:
        same = replace(row, label=normal_text(row.label), extra=normal_text(row.extra))
        hashes.append(row_hash(account_id, row, seen[same]))
        seen[same] += 1
    return hashes


def repeat_of(account_id: int, row: StagedRow, stored_hash: str) -> int:
    """The counter a stored row was hashed with, which only its hash keeps (#155)."""
    repeat = 0
    while row_hash(account_id, row, repeat) != stored_hash:
        repeat += 1
        if repeat > MAX_REPEAT:
            raise ValueError("This row's hash doesn't match the row.")
    return repeat


def _day_closings(rows: Sequence[StagedRow]) -> Iterator[tuple[date, set[int]]]:
    """Each day with its possible closing balances; rows oldest first. Empty: a miss.

    The bank's order within a day isn't trusted. A day opens at one of the previous day's
    possible closings. When none is known (the first day, or the day after a miss), any row
    can be the day's first: its balance minus its amount is a possible opening. A day's
    possible closings are its openings plus its amounts that equal one of its balances.
    """
    closings: set[int] = set()
    for day, group in groupby(rows, key=lambda row: row.date):
        day_rows = list(group)
        total = sum(row.amount_minor for row in day_rows)
        balances = {row.balance_minor for row in day_rows}
        openings = closings or {row.balance_minor - row.amount_minor for row in day_rows}
        closings = {opening + total for opening in openings} & balances
        yield day, closings


def days_that_miss(rows: Sequence[StagedRow]) -> list[date]:
    """Days whose movements don't add up to one of their balances; rows oldest first."""
    return [day for day, closings in _day_closings(rows) if not closings]


def single_closings(rows: Sequence[StagedRow]) -> dict[date, int]:
    """Each day with exactly one possible closing balance, with it; rows oldest first."""
    return {day: next(iter(c)) for day, c in _day_closings(rows) if len(c) == 1}


def closing_balance(rows: Sequence[StagedRow]) -> int | None:
    """The file's closing balance; None when its last day doesn't tell a single one (#135)."""
    return single_closings(rows).get(rows[-1].date) if rows else None
