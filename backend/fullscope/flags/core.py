"""Gaps between two balances that the entries don't explain (ADR-0015), pure.

Between two balances of an account that follow each other, (d1, B1) and (d2, B2):
gap = B2 - B1 - (changes dated after d1, up to and including d2). A balance is end of day,
so changes on d1 are already in B1. Amounts are the account's own (a liability's is what's
owed), in exact minor units: no tolerance, no rate.

ADR-0015's rows, first match wins: the first balance isn't flagged; nor is a gap while no
change is dated on or before d2; a wallet reads them as cash spending; a vehicle reads every
gap as depreciation (ADR-0022); valuation accounts are left out by the caller.
"""

from dataclasses import dataclass, replace
from datetime import date, timedelta


@dataclass(frozen=True)
class Flag:
    account_id: int
    start: date  # the day after the earlier balance
    end: date  # the later balance's day
    amount_minor: int  # what the entries miss, with the balances' sign
    before_minor: int  # the earlier balance
    after_minor: int  # the later balance


def gaps(
    account_id: int,
    balances: list[tuple[date, int]],
    changes: list[tuple[date, int]],
    before_entries: bool = False,
) -> list[Flag]:
    """The account's flags, oldest first. `changes`: each posting as it changes the amount.

    `before_entries`: also the gaps before the first change, which ADR-0015's second row
    otherwise leaves to unexplained changes (a vehicle's, ADR-0022).
    """
    ordered = sorted(balances)
    first_change = min((day for day, _ in changes), default=None)
    flags: list[Flag] = []
    for (d1, b1), (d2, b2) in zip(ordered, ordered[1:], strict=False):
        if not before_entries and (first_change is None or first_change > d2):
            continue
        explained = sum(minor for day, minor in changes if d1 < day <= d2)
        gap = b2 - b1 - explained
        if gap:
            flags.append(Flag(account_id, d1 + timedelta(days=1), d2, gap, b1, b2))
    return flags


def cash_spending(
    account_id: int, balances: list[tuple[date, int]], changes: list[tuple[date, int]]
) -> list[Flag]:
    """A wallet's cash spending between counts (ADR-0017): each gap with the opposite sign.

    The same pairs and rows as `gaps`, so retyping an account turns one into the other.
    A positive amount is money spent; a negative one, a surplus that reduces it.
    """
    return [replace(f, amount_minor=-f.amount_minor) for f in gaps(account_id, balances, changes)]


def depreciation(
    account_id: int, balances: list[tuple[date, int]], changes: list[tuple[date, int]]
) -> list[Flag]:
    """A vehicle's depreciation between two values (ADR-0022): each gap with the opposite sign.

    From the first value on: a car usually has no entries, so no gap waits for one.
    A positive amount is a fall in value; a negative one, a rise that reduces it.
    """
    found = gaps(account_id, balances, changes, before_entries=True)
    return [replace(f, amount_minor=-f.amount_minor) for f in found]
