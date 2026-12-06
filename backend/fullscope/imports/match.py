"""Transfers between the user's own accounts, matched on both sides (#137, ADR-0019). Pure.

A leg is an open imported row, or the free side of a transfer entry already in the journal
(made by hand, or confirmed from the other account's import). An outflow pairs with an
inflow of the same amount in another account, 0 to 4 days later. Matching only suggests.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from fullscope.imports.suggest import is_bizum

WINDOW_DAYS = 4
PAIRS_LISTED = 10


@dataclass(frozen=True)
class Leg:
    row_id: int | None  # an open imported row; otherwise an entry's free side
    entry_id: int | None
    account_id: int  # where this leg's money moves
    currency: str
    date: date
    amount_minor: int  # on account_id: negative = outflow
    label: str | None  # the bank's text, if known
    # An entry's leg pairs only with a row of the account whose side is free.
    pair_account_id: int | None = None


@dataclass(frozen=True)
class Matches:
    pairs: dict[Leg, Leg]  # both ways
    ties: frozenset[Leg]  # more than one candidate at the nearest gap: the user chooses


def can_pair(a: Leg, b: Leg) -> bool:
    """Any date: the window only limits suggestions."""
    return (
        (a.row_id is not None or b.row_id is not None)
        and a.account_id != b.account_id
        and a.currency == b.currency
        and a.amount_minor == -b.amount_minor != 0
        and a.pair_account_id in (None, b.account_id)
        and b.pair_account_id in (None, a.account_id)
    )


def gap(a: Leg, b: Leg) -> int:
    """Days from the outflow to the inflow; negative when the inflow comes first."""
    out, into = (a, b) if a.amount_minor < 0 else (b, a)
    return (into.date - out.date).days


def match(legs: Sequence[Leg]) -> Matches:
    """One to one, nearest gap first. A leg with two candidates at its nearest gap gets no
    pair, nor do those candidates; the other legs still pair."""
    legs = [leg for leg in legs if leg.row_id is None or not is_bizum(leg.label or "")]
    by_amount: dict[tuple[str, int], list[Leg]] = {}
    for leg in legs:
        by_amount.setdefault((leg.currency, abs(leg.amount_minor)), []).append(leg)
    candidates = [
        (gap(a, b), a, b)
        for group in by_amount.values()
        for i, a in enumerate(group)
        for b in group[i + 1 :]
        if can_pair(a, b) and 0 <= gap(a, b) <= WINDOW_DAYS
    ]
    pairs: dict[Leg, Leg] = {}
    ties: set[Leg] = set()
    for days in range(WINDOW_DAYS + 1):
        level = [
            (a, b) for d, a, b in candidates if d == days and not {a, b} & (pairs.keys() | ties)
        ]
        count = Counter(leg for pair in level for leg in pair)
        for a, b in level:
            if count[a] == 1 and count[b] == 1:
                pairs[a], pairs[b] = b, a
            else:
                ties.update((a, b))
    return Matches(pairs, frozenset(ties))


def pairs_for(leg: Leg, legs: Sequence[Leg]) -> list[Leg]:
    """What the user can pair `leg` with by hand: any date, nearest first."""
    found = [other for other in legs if can_pair(leg, other)]
    found.sort(key=lambda other: (abs(gap(leg, other)), other.date, other.row_id or 0))
    return found[:PAIRS_LISTED]
