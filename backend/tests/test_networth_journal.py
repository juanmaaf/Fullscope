"""Net worth from the journal (#117): balances plus the postings after them."""

import random
from collections import defaultdict
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Any, NamedTuple

from fastapi.testclient import TestClient

from fullscope.accounts.core import AccountType, Kind, kind_of
from fullscope.db import SessionLocal
from fullscope.journal.models import Entry, Posting
from fullscope.money.currencies import MINOR_UNITS
from fullscope.networth.core import (
    AccountData,
    Line,
    Rates,
    allocation,
    history,
    net_worth,
)

D = date.fromisoformat


def account(
    balances: dict[str, int],
    postings: dict[str, int] | None = None,
    account_type: AccountType = AccountType.CASH,
    currency: str = "EUR",
) -> AccountData:
    return AccountData(
        id=1,
        name="Bank",
        type=account_type,
        currency=currency,
        balances=[(D(day), minor) for day, minor in balances.items()],
        postings=[(D(day), minor) for day, minor in (postings or {}).items()],
    )


def total(on: str, accounts: list[AccountData], rates: Rates | None = None) -> int:
    return net_worth(D(on), "EUR", accounts, rates or {}).net_minor


# --- Golden test: with no entries, the figures are v0.2.0's to the integer. ---
# The functions below are a frozen copy of networth/core.py at v0.2.0; never update them.


def latest_on_or_before[T](items: list[tuple[date, T]], on: date) -> tuple[date, T] | None:
    eligible = [item for item in items if item[0] <= on]
    return max(eligible, key=lambda item: item[0]) if eligible else None


def convert(minor: int, currency: str, rate: str, base: str) -> int:
    with localcontext() as context:
        context.prec = 80
        value = Decimal(minor).scaleb(-MINOR_UNITS[currency]) * Decimal(rate)
        return int(value.scaleb(MINOR_UNITS[base]).quantize(Decimal(1), rounding=ROUND_HALF_UP))


class V020Line(NamedTuple):
    account_id: int | None
    type: AccountType
    balance_date: date | None
    balance_minor: int | None
    rate: str | None
    rate_date: date | None
    value_minor: int | None


def v0_2_0_lines(on: date, base: str, accounts: list[AccountData], rates: Rates) -> list[V020Line]:
    lines: list[V020Line] = []
    for a in accounts:
        balance = latest_on_or_before(a.balances, on)
        if balance is None:
            continue
        rate, rate_date, value = None, None, balance[1]
        if a.currency != base:
            found = latest_on_or_before(rates.get(a.currency, []), on)
            if found is None:
                value = None
            else:
                rate_date, rate = found
                value = convert(balance[1], a.currency, rate, base)
        lines.append(V020Line(a.id, a.type, *balance, rate, rate_date, value))
    return lines


def as_v0_2_0(line: Line) -> V020Line:
    return V020Line(
        line.account_id,
        line.type,
        line.balance_date,
        line.balance_minor,
        line.rate,
        line.rate_date,
        line.value_minor,
    )


def v0_2_0_dates(accounts: list[AccountData], rates: Rates, today: date) -> list[date]:
    balance_dates = {d for a in accounts for d, _ in a.balances}
    first = min(balance_dates)
    rate_dates = {d for r in rates.values() for d, _ in r}
    return sorted({d for d in balance_dates | rate_dates if first <= d <= today} | {today})


def fake_data(seed: int) -> tuple[list[AccountData], Rates]:
    """One account per type in EUR, USD and JPY; 60 balances and 12 rates over 2 years."""
    rng = random.Random(seed)  # noqa: S311 (fake data, not security)
    start = date(2025, 1, 1)
    new = (AccountType.WALLET, AccountType.VEHICLE, AccountType.PERSON)
    types = [t for t in AccountType if t not in new]  # v0.2.0's types, as golden
    currencies = ["EUR", "USD", "JPY"] * 3
    balances: dict[int, dict[date, int]] = defaultdict(dict)
    for i in range(60):
        account_id = i % len(types) + 1
        balances[account_id][start + timedelta(days=rng.randrange(730))] = rng.randrange(
            -(10**9), 10**11
        )
    balances[1][date(2025, 6, 30)] = 123456  # two accounts with a balance on the same date
    balances[2][date(2025, 6, 30)] = 654321
    accounts = [
        AccountData(
            id=i + 1,
            name=f"Account {i + 1}",
            type=types[i],
            currency=currencies[i],
            balances=sorted(balances[i + 1].items()),
        )
        for i in range(len(types))
    ]
    rates: Rates = defaultdict(list)
    for i in range(12):
        currency = "USD" if i % 2 else "JPY"
        day = start + timedelta(days=rng.randrange(730))
        digits, decimals = rng.randrange(1, 10**6), rng.randrange(2, 9)
        rate = f"{digits // 10**decimals}.{digits % 10**decimals:0{decimals}d}"
        rates[currency].append((day, rate))
    return accounts, rates


def test_golden_with_no_entries_every_figure_equals_v0_2_0() -> None:
    accounts, rates = fake_data(seed=117)
    assert {kind_of(a.type) for a in accounts} == {Kind.ASSET, Kind.LIABILITY}
    today = date(2026, 12, 6)
    days = {d for a in accounts for d, _ in a.balances} | {d for r in rates.values() for d, _ in r}
    days = {d + timedelta(days=shift) for d in days for shift in (-1, 0, 1)} | {today}

    for on in sorted(days):
        expected = v0_2_0_lines(on, "EUR", accounts, rates)
        result = net_worth(on, "EUR", accounts, rates)
        assert [as_v0_2_0(ln) for ln in result.lines] == expected
        assets = sum(ln.value_minor or 0 for ln in expected if kind_of(ln.type) == Kind.ASSET)
        liabilities = sum(
            ln.value_minor or 0 for ln in expected if kind_of(ln.type) == Kind.LIABILITY
        )
        assert (result.assets_minor, result.liabilities_minor, result.net_minor) == (
            assets,
            liabilities,
            assets - liabilities,
        )
        by_type: dict[AccountType, int] = defaultdict(int)
        for ln in expected:
            if ln.value_minor is not None:
                by_type[ln.type] += ln.value_minor
        groups = allocation(on, "EUR", accounts, rates)
        assert {g.type: g.value_minor for g in groups.assets + groups.liabilities} == by_type

    points = history("EUR", accounts, rates, today)
    assert [p.on for p in points] == v0_2_0_dates(accounts, rates, today)


# --- The plan's cases (#117). EUR base; minor units. ---


def test_postings_after_a_balance_move_the_amount() -> None:
    accounts = [account({"2026-03-01": 100000}, {"2026-03-05": -20000})]
    assert total("2026-03-04", accounts) == 100000
    assert total("2026-03-05", accounts) == 80000
    assert total("2026-03-31", accounts) == 80000


def test_a_balance_already_includes_postings_on_its_own_day() -> None:
    accounts = [account({"2026-03-01": 100000}, {"2026-03-01": -20000})]
    assert total("2026-03-01", accounts) == 100000
    assert total("2026-03-02", accounts) == 100000


def test_a_later_balance_wins() -> None:
    accounts = [account({"2026-03-01": 100000, "2026-03-10": 75000}, {"2026-03-05": -20000})]
    assert total("2026-03-10", accounts) == 75000


def test_postings_before_the_first_balance_count_from_zero() -> None:
    accounts = [account({"2026-03-01": 60000}, {"2026-02-01": 50000})]
    assert total("2026-02-15", accounts) == 50000
    assert total("2026-03-01", accounts) == 60000


def test_an_account_with_postings_and_no_balance_is_shown() -> None:
    result = net_worth(D("2026-03-31"), "EUR", [account({}, {"2026-03-05": 1500})], {})
    [line] = result.lines
    assert (line.balance_date, line.balance_minor) == (None, None)
    assert (line.postings_minor, line.postings_count, line.value_minor) == (1500, 1, 1500)


def test_a_card_purchase_raises_what_is_owed() -> None:
    card = account({"2026-03-01": 30000}, {"2026-03-03": -4500}, AccountType.CREDIT_CARD)
    before = net_worth(D("2026-03-02"), "EUR", [card], {})
    after = net_worth(D("2026-03-03"), "EUR", [card], {})
    assert after.liabilities_minor == 34500
    assert after.net_minor == before.net_minor - 4500


def test_a_foreign_account_is_converted_with_its_postings() -> None:
    usd = account({"2026-03-01": 100000}, {"2026-03-05": 10000}, currency="USD")
    assert total("2026-03-05", [usd], {"USD": [(D("2026-03-01"), "0.90")]}) == 99000


def test_balance_and_postings_are_rounded_once_per_account() -> None:
    # 100.02 USD x 0.5 = 50.01 EUR; rounding each piece would give 50.01 + 0.01 = 50.02.
    usd = account({"2026-03-01": 10001}, {"2026-03-05": 1}, currency="USD")
    assert total("2026-03-05", [usd], {"USD": [(D("2026-03-01"), "0.5")]}) == 5001


def test_a_line_names_the_balance_and_the_postings_after_it() -> None:
    accounts = [account({"2026-03-01": 100000}, {"2026-03-05": -20000, "2026-03-07": -500})]
    [line] = net_worth(D("2026-03-31"), "EUR", accounts, {}).lines
    assert (line.balance_date, line.balance_minor) == (D("2026-03-01"), 100000)
    assert (line.postings_minor, line.postings_count, line.value_minor) == (-20500, 2, 79500)


def test_nothing_recorded_is_zero_with_an_empty_history() -> None:
    assert total("2026-03-31", [account({})]) == 0
    assert history("EUR", [account({})], {}, D("2026-03-31")) == []


def test_history_has_a_point_on_each_posting_date() -> None:
    accounts = [account({"2026-03-01": 100000, "2026-04-01": 90000}, {"2026-03-15": -5000})]
    points = history("EUR", accounts, {}, D("2026-04-20"))
    assert [(p.on, p.net_minor) for p in points] == [
        (D("2026-03-01"), 100000),
        (D("2026-03-15"), 95000),
        (D("2026-04-01"), 90000),
        (D("2026-04-20"), 90000),
    ]


def test_history_starts_at_the_first_posting_before_any_balance() -> None:
    accounts = [replace(account({"2026-03-01": 100}), postings=[(D("2026-02-01"), 50)])]
    assert history("EUR", accounts, {}, D("2026-03-01"))[0].on == D("2026-02-01")


# --- Through the database and the API. ---


def test_deleting_a_later_balance_falls_back_to_the_earlier_one_plus_postings(
    signed_in: TestClient,
) -> None:
    signed_in.put("/api/base-currency", json={"code": "EUR"})
    bank = signed_in.post(
        "/api/accounts", json={"name": "Bank", "type": "cash", "currency": "EUR"}
    ).json()["id"]
    for day, amount in [("2026-03-01", "1000.00"), ("2026-03-10", "750.00")]:
        signed_in.put(f"/api/accounts/{bank}/balances/{day}", json={"amount": amount})
    with SessionLocal() as db:
        entry = Entry(date=D("2026-03-05"), template="manual", created_at=datetime.now(UTC))
        entry.postings.extend(
            [
                Posting(account_id=bank, currency="EUR", amount_minor=-20000),
                Posting(system_code="629.EF", currency="EUR", amount_minor=20000),
            ]
        )
        db.add(entry)
        db.commit()

    def on_10_march() -> dict[str, Any]:
        return signed_in.get("/api/net-worth", params={"on": "2026-03-10"}).json()

    assert on_10_march()["net_worth"] == "750.00"
    signed_in.delete(f"/api/accounts/{bank}/balances/2026-03-10")
    body = on_10_march()
    assert body["net_worth"] == "800.00"
    [line] = body["lines"]
    assert (line["balance_date"], line["balance"]) == ("2026-03-01", "1000.00")
    assert (line["postings"], line["postings_count"]) == ("-200.00", 1)
