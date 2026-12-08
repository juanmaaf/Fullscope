"""Net worth on a date: the rule agreed in #10, pure (no database, no web).

1. Each account counts its latest balance on or before the date, plus its postings dated
   after that balance and on or before the date (#117). A balance is end of day: postings
   on its own date are already in it. Without a balance, the postings alone count.
   Liabilities store the amount owed, so a credit (negative posting) raises it.
2. A foreign balance is converted with the latest rate on or before the date (ADR-0010);
   without one, the account is left out and the result is incomplete.
3. Conversion is exact (Decimal, 80 digits), then rounded once per account to the base
   currency's minor units, half away from zero. Integers are summed, so the total
   equals the sum of the lines.
4. Net worth = assets - liabilities (liabilities are amounts owed).
5. Money in transit (572.TR, #138) counts as an asset line per currency, from its postings
   alone, while it isn't zero.
6. A person's account (552, ADR-0024) holds a signed amount: positive, they owe you, an asset;
   negative, you owe them, a liability of the amount owed.

Allocation (#11) groups the same lines by account type, so the two always agree.
"""

from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, localcontext

from fullscope.accounts.core import AccountType, Kind, kind_of
from fullscope.money.currencies import MINOR_UNITS

# Amounts have at most 16 digits and rates at most 40 characters: their product fits.
PRECISION = 80


@dataclass(frozen=True)
class AccountData:
    id: int | None  # None: money in transit in `currency` (#138)
    name: str | None  # None for money in transit: the frontend names it
    type: AccountType
    currency: str
    balances: list[tuple[date, int]]  # (date, minor units of `currency`)
    # (entry date, minor units of `currency`), positive = debit (ADR-0015)
    postings: list[tuple[date, int]] = field(default_factory=list[tuple[date, int]])


# currency -> [(from date, rate as decimal text)]: 1 unit of currency = rate base units.
Rates = dict[str, list[tuple[date, str]]]


@dataclass(frozen=True)
class Line:
    """One account's part of the figure, and the records that produced it."""

    account_id: int | None  # None: money in transit (#138)
    name: str | None
    type: AccountType
    kind: Kind
    currency: str
    balance_date: date | None  # None: postings only, no balance yet
    balance_minor: int | None
    postings_minor: int  # the postings after the balance, as they change the amount
    postings_count: int
    rate: str | None  # None: same currency as the base, or no rate (then value is None)
    rate_date: date | None
    value_minor: int | None  # in the base currency; None when the rate is missing


@dataclass(frozen=True)
class NetWorth:
    on: date
    base: str
    assets_minor: int
    liabilities_minor: int
    net_minor: int
    incomplete: list[str]  # currencies with no rate on or before `on`
    lines: list[Line]
    started: list[str] = field(default_factory=list[str])  # accounts whose first record is `on`


def latest_on_or_before[T](items: list[tuple[date, T]], on: date) -> tuple[date, T] | None:
    eligible = [item for item in items if item[0] <= on]
    return max(eligible, key=lambda item: item[0]) if eligible else None


def convert(minor: int, currency: str, rate: str, base: str) -> int:
    """Minor units of `currency` -> minor units of `base`, rounded half away from zero."""
    with localcontext() as context:
        context.prec = PRECISION
        value = Decimal(minor).scaleb(-MINOR_UNITS[currency]) * Decimal(rate)
        in_base_minor = value.scaleb(MINOR_UNITS[base])
        return int(in_base_minor.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def amount_on(account: AccountData, on: date) -> tuple[tuple[date, int] | None, list[int]] | None:
    """The latest balance on or before `on`, and the postings after it up to `on`, each as it
    changes the account's amount. None when there is neither."""
    balance = latest_on_or_before(account.balances, on)
    sign = 1 if kind_of(account.type) == Kind.ASSET else -1
    postings = [
        sign * minor
        for day, minor in account.postings
        if day <= on and (balance is None or day > balance[0])
    ]
    if balance is None and not postings:
        return None
    return balance, postings


def side(account_type: AccountType, minor: int) -> Kind:
    """Where an account counts. A person (552, ADR-0024) by sign: positive, they owe you (an
    asset); negative, you owe them (a liability, counted as the amount owed)."""
    if account_type == AccountType.PERSON:
        return Kind.LIABILITY if minor < 0 else Kind.ASSET
    return kind_of(account_type)


def _line(account: AccountData, on: date, base: str, rates: Rates) -> Line | None:
    found_amount = amount_on(account, on)
    if found_amount is None:
        return None
    balance, postings = found_amount
    balance_date, balance_minor = balance or (None, None)
    minor = (balance_minor or 0) + sum(postings)
    if account.id is None and minor == 0:
        return None  # nothing in transit on this date
    kind = side(account.type, minor)
    rate, rate_date, value = None, None, minor
    if account.currency != base:
        found = latest_on_or_before(rates.get(account.currency, []), on)
        if found is None:
            value = None
        else:
            rate_date, rate = found
            value = convert(minor, account.currency, rate, base)
    if account.type == AccountType.PERSON and value is not None:
        value = abs(value)  # what they owe you, or what you owe them
    return Line(
        account.id,
        account.name,
        account.type,
        kind,
        account.currency,
        balance_date,
        balance_minor,
        sum(postings),
        len(postings),
        rate,
        rate_date,
        value,
    )


def net_worth(on: date, base: str, accounts: list[AccountData], rates: Rates) -> NetWorth:
    lines = [line for a in accounts if (line := _line(a, on, base, rates)) is not None]
    assets = sum(ln.value_minor or 0 for ln in lines if ln.kind == Kind.ASSET)
    liabilities = sum(ln.value_minor or 0 for ln in lines if ln.kind == Kind.LIABILITY)
    incomplete = sorted({ln.currency for ln in lines if ln.value_minor is None})
    return NetWorth(on, base, assets, liabilities, assets - liabilities, incomplete, lines)


def history(base: str, accounts: list[AccountData], rates: Rates, today: date) -> list[NetWorth]:
    """Net worth on each date something starts to apply, from the first record to today. A point
    names the accounts that start on it (#205), so the chart can explain the step."""
    record_dates = {d for a in accounts for d, _ in a.balances + a.postings}
    if not record_dates:
        return []
    first = min(record_dates)
    rate_dates = {d for currency_rates in rates.values() for d, _ in currency_rates}
    dates = {d for d in record_dates | rate_dates if first <= d <= today}
    if first <= today:
        dates.add(today)
    first_records: dict[date, list[str]] = defaultdict(list)
    for a in accounts:
        records = a.balances + a.postings
        if a.name is not None and records:  # money in transit is not an account
            first_records[min(d for d, _ in records)].append(a.name)
    points = [net_worth(d, base, accounts, rates) for d in sorted(dates)]
    # The first point is never marked: the line starts there anyway.
    return [replace(p, started=sorted(first_records[p.on])) if p.on != first else p for p in points]


@dataclass(frozen=True)
class Group:
    type: AccountType
    value_minor: int  # in the base currency
    share: Decimal | None  # % of its side, 1 decimal; None when the side's total is 0 or less
    accounts: list[str | None]  # names of the accounts summed; None: money in transit


@dataclass(frozen=True)
class Allocation:
    on: date
    base: str
    incomplete: list[str]
    assets: list[Group]
    liabilities: list[Group]


def share(value_minor: int, total_minor: int) -> Decimal | None:
    """value / total as a percentage, rounded to 1 decimal half away from zero."""
    if total_minor <= 0:
        return None
    with localcontext() as context:
        context.prec = PRECISION
        percent = Decimal(value_minor) * 100 / Decimal(total_minor)
        rounded = percent.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
        return rounded.copy_abs() if rounded.is_zero() else rounded  # no "-0.0"


def _groups(lines: list[Line], kind: Kind) -> list[Group]:
    by_type: dict[AccountType, int] = defaultdict(int)
    names: dict[AccountType, set[str | None]] = defaultdict(set)  # money in transit once
    for line in lines:
        if line.kind == kind and line.value_minor is not None:
            by_type[line.type] += line.value_minor
            names[line.type].add(line.name)
    total = sum(by_type.values())
    largest_first = sorted(by_type.items(), key=lambda item: (-item[1], item[0]))
    return [
        Group(t, v, share(v, total), sorted(names[t], key=lambda n: (n is None, n or "")))
        for t, v in largest_first
    ]


def allocation(on: date, base: str, accounts: list[AccountData], rates: Rates) -> Allocation:
    result = net_worth(on, base, accounts, rates)
    return Allocation(
        on,
        base,
        result.incomplete,
        _groups(result.lines, Kind.ASSET),
        _groups(result.lines, Kind.LIABILITY),
    )
