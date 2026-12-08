"""Fund math, pure (ADR-0018): a fund's position and the cost a redemption removes.

1. A fund's unrealised gain (its 133 sub-account) = the gaps between its values (ADR-0015's
   rows, `flags.core.gaps`) minus its explicit 133 postings. When its first entry is dated on
   or before its first value, the fund starts at 0 the day before that entry, so the first
   value's gap to the entries counts too.
2. Cost = value - unrealised gain. A fund with values only has cost = value, gain 0.
3. Cost removed = cost x amount / book value, rounded once, half away from zero (ADR-0020),
   never more than the cost; the whole holding removes all the cost. The caller reads the
   cost and the book value just before the entry as `position` on the day before it.

Amounts are minor units of the fund's currency, positive = debit, as `gaps` takes them.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from fullscope.flags.core import gaps
from fullscope.networth.core import latest_on_or_before


class NeedsValue(ValueError):
    def __init__(self) -> None:
        super().__init__("record the fund's value first")


@dataclass(frozen=True)
class Position:
    value_minor: int
    cost_minor: int
    gain_minor: int  # unrealised: the fund's 133 sub-account


def cost_removed(cost_minor: int, book_minor: int, amount_minor: int, whole: bool = False) -> int:
    """The cost a redemption or switch out of `amount_minor` removes; gain = amount - this."""
    if amount_minor <= 0:
        raise ValueError("the amount must be positive")
    if whole:
        return cost_minor
    if book_minor <= 0:
        raise NeedsValue
    if cost_minor <= 0:
        return 0
    quotient, remainder = divmod(cost_minor * amount_minor, book_minor)
    rounded = quotient + (1 if 2 * remainder >= book_minor else 0)
    return min(rounded, cost_minor)


def position(
    values: list[tuple[date, int]],
    postings: list[tuple[date, int]],
    unrealised: list[tuple[date, int]],
    on: date,
) -> Position | None:
    """The fund at the end of `on`; None before its first value or entry.

    `values`: its balance records; `postings`: its entries' postings to the fund;
    `unrealised`: its explicit 133 postings (a redemption's or switch's gain legs).
    """
    values_now = [item for item in values if item[0] <= on]
    postings_now = [item for item in postings if item[0] <= on]
    if not values_now and not postings_now:
        return None

    latest = latest_on_or_before(values_now, on)
    since = latest[0] if latest else date.min
    value = (latest[1] if latest else 0) + sum(m for day, m in postings_now if day > since)

    first_entry = min((day for day, _ in postings_now), default=None)
    first_value = min((day for day, _ in values_now), default=None)
    balances = list(values_now)
    if first_entry is not None and (first_value is None or first_entry <= first_value):
        balances.append((first_entry - timedelta(days=1), 0))
    found = sum(flag.amount_minor for flag in gaps(0, balances, postings_now))
    gain = found - sum(m for day, m in unrealised if day <= on)
    return Position(value, value - gain, gain)
