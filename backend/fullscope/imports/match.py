"""Transfers between the user's own accounts, matched on both sides (#137, ADR-0019). Pure.

A leg is an open imported row, or the free side of a transfer entry already in the journal
(made by hand, or confirmed from the other account's import). An outflow pairs with an
inflow of the same amount in another account, 0 to 4 days later. Matching only suggests.
"""

import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from fullscope.imports.suggest import fold, is_bizum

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


def _days(a: Leg, b: Leg) -> int | None:
    """How far apart two legs are for a suggestion, or None outside the window.

    Two rows: the inflow 0 to 4 days after the outflow. A row and an entry: 4 days either way,
    since the entry's date may be one the user typed, not the bank's.
    """
    days = gap(a, b) if a.row_id is not None and b.row_id is not None else abs(gap(a, b))
    return days if 0 <= days <= WINDOW_DAYS else None


def match(legs: Sequence[Leg]) -> Matches:
    """One to one, nearest gap first. A leg with two candidates at its nearest gap gets no
    pair, nor do those candidates; the other legs still pair.

    Rows match entries already in the journal first, then the rows left pair with each other:
    two rows of a transfer that is already there must link to it, not make a second one.
    """
    legs = [leg for leg in legs if leg.row_id is None or not is_bizum(leg.label or "")]
    by_amount: dict[tuple[str, int], list[Leg]] = {}
    for leg in legs:
        by_amount.setdefault((leg.currency, abs(leg.amount_minor)), []).append(leg)
    candidates = [
        (days, a, b)
        for group in by_amount.values()
        for i, a in enumerate(group)
        for b in group[i + 1 :]
        if can_pair(a, b) and (days := _days(a, b)) is not None
    ]
    pairs: dict[Leg, Leg] = {}
    ties: set[Leg] = set()
    with_entry = [c for c in candidates if c[1].entry_id is not None or c[2].entry_id is not None]
    rows_only = [c for c in candidates if c not in with_entry]
    for phase in (with_entry, rows_only):
        before = set(ties)
        for days in range(WINDOW_DAYS + 1):
            level = [
                (a, b) for d, a, b in phase if d == days and not {a, b} & (pairs.keys() | ties)
            ]
            count = Counter(leg for pair in level for leg in pair)
            for a, b in level:
                if count[a] == 1 and count[b] == 1:
                    pairs[a], pairs[b] = b, a
                else:
                    ties.update((a, b))
        for a, b in _equal_runs(ties - before):
            ties -= {a, b}
            pairs[a], pairs[b] = b, a
    return Matches(pairs, frozenset(ties))


def _equal_runs(tied: set[Leg]) -> list[tuple[Leg, Leg]]:
    """Pairs for tied legs that are a run of equal transfers, in date order.

    Equal legs out of one account and into one other can be swapped without changing a
    balance, so the choice is arbitrary: pair them earliest with earliest. A run pairs only
    when both sides have as many legs and every pair is inside its window.
    """
    groups: dict[tuple[str, int], list[Leg]] = {}
    for leg in tied:
        groups.setdefault((leg.currency, abs(leg.amount_minor)), []).append(leg)
    found: list[tuple[Leg, Leg]] = []
    for group in groups.values():
        outs = sorted((x for x in group if x.amount_minor < 0), key=_order)
        ins = sorted((x for x in group if x.amount_minor > 0), key=_order)
        if len(outs) != len(ins) or len({(x.account_id, x.pair_account_id) for x in outs}) > 1:
            continue
        if len({(x.account_id, x.pair_account_id) for x in ins}) > 1:
            continue
        run = list(zip(outs, ins, strict=True))
        if all(can_pair(a, b) and _days(a, b) is not None for a, b in run):
            found += run
    return found


def _order(leg: Leg) -> tuple[date, int, int]:
    return (leg.date, leg.row_id or 0, leg.entry_id or 0)


def pairs_for(leg: Leg, legs: Sequence[Leg]) -> list[Leg]:
    """What the user can pair `leg` with by hand: any date, nearest first, entries first."""
    found = [other for other in legs if can_pair(leg, other)]
    found.sort(
        key=lambda other: (
            abs(gap(leg, other)),
            other.row_id is not None,
            other.date,
            other.row_id or 0,
        )
    )
    return found[:PAIRS_LISTED]


# Fund buys and the cash rows that paid them (#204, ADR-0026)


def words_named(fund: str, text: str) -> int:
    """How many of the fund's words the bank's text has: it often cuts the name short."""
    return len(set(re.findall(r"\w+", fold(fund))) & set(re.findall(r"\w+", fold(text))))


def by_name(options: Mapping[tuple[int, int], int]) -> dict[int, int]:
    """buy -> cash row, one to one, from each possible pair's words_named.

    A pair is taken when no other option of its buy or of its row names the fund as well, so
    a lone option needs no name. Then again with what is left; the rest are ties.
    """
    left, pairs = dict(options), dict[int, int]()
    while True:
        found = [
            (buy, row)
            for (buy, row), words in left.items()
            if all(words > w for (b, r), w in left.items() if (b == buy) != (r == row))
        ]
        if not found:
            return pairs
        pairs.update(found)
        rows = set(pairs.values())
        left = {k: w for k, w in left.items() if k[0] not in pairs and k[1] not in rows}
