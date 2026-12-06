"""Staging an import: exact minor units, row identity, the per-day balance check (ADR-0019)."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from hashlib import sha256
from itertools import groupby

from fullscope.balances.core import MAX_MINOR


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


def _normal(text: str) -> str:
    return " ".join(text.split())


def row_hashes(account_id: int, rows: Sequence[StagedRow]) -> list[str]:
    """One hash per row; identical rows in one file are told apart by a counter."""
    seen: Counter[tuple[object, ...]] = Counter()
    hashes: list[str] = []
    for row in rows:
        key = (
            account_id,
            row.date.isoformat(),
            row.value_date.isoformat(),
            _normal(row.label),
            _normal(row.extra),
            row.amount_minor,
            row.balance_minor,
        )
        hashes.append(sha256("\x1f".join(map(str, (*key, seen[key]))).encode()).hexdigest())
        seen[key] += 1
    return hashes


def days_that_miss(rows: Sequence[StagedRow]) -> list[date]:
    """Days whose movements don't add up to one of their balances; rows oldest first.

    The bank's order within a day isn't trusted. A day opens at one of the previous day's
    possible closings. When none is known (the first day, or the day after a miss), any row
    can be the day's first: its balance minus its amount is a possible opening. A day's
    possible closings are its openings plus its amounts that equal one of its balances.
    """
    closings: set[int] = set()
    misses: list[date] = []
    for day, group in groupby(rows, key=lambda row: row.date):
        day_rows = list(group)
        total = sum(row.amount_minor for row in day_rows)
        balances = {row.balance_minor for row in day_rows}
        openings = closings or {row.balance_minor - row.amount_minor for row in day_rows}
        closings = {opening + total for opening in openings} & balances
        if not closings:
            misses.append(day)
    return misses
