from dataclasses import replace
from datetime import date

from fullscope.accounts.core import AccountType
from fullscope.networth.core import AccountData, history, net_worth

D = date.fromisoformat


def account(
    balances: dict[str, int],
    account_type: AccountType = AccountType.CASH,
    currency: str = "EUR",
    account_id: int = 1,
) -> AccountData:
    return AccountData(
        id=account_id,
        name=f"Account {account_id}",
        type=account_type,
        currency=currency,
        balances=[(D(day), minor) for day, minor in balances.items()],
    )


def rates(**by_currency: dict[str, str]) -> dict[str, list[tuple[date, str]]]:
    return {c: [(D(day), rate) for day, rate in r.items()] for c, r in by_currency.items()}


def total(
    on: str, accounts: list[AccountData], base: str = "EUR", **rate_args: dict[str, str]
) -> int:
    return net_worth(D(on), base, accounts, rates(**rate_args)).net_minor


def test_nothing_recorded_is_zero_and_complete() -> None:
    result = net_worth(D("2026-01-31"), "EUR", [], {})
    assert (result.net_minor, result.incomplete, result.lines) == (0, [], [])
    assert history("EUR", [], {}, D("2026-01-31")) == []


def test_a_balance_counts_from_the_day_it_is_recorded() -> None:
    accounts = [account({"2026-01-31": 10000})]
    assert total("2026-01-30", accounts) == 0
    assert total("2026-01-31", accounts) == 10000
    assert total("2026-02-15", accounts) == 10000


def test_the_latest_balance_on_or_before_the_date_counts() -> None:
    accounts = [account({"2026-02-28": 15000, "2026-01-31": 10000})]
    assert total("2026-02-27", accounts) == 10000
    assert total("2026-02-28", accounts) == 15000


def test_liabilities_subtract() -> None:
    accounts = [
        account({"2026-01-31": 100000}),
        account({"2026-01-31": 30000}, account_type=AccountType.MORTGAGE, account_id=2),
    ]
    result = net_worth(D("2026-01-31"), "EUR", accounts, {})
    assert (result.assets_minor, result.liabilities_minor, result.net_minor) == (
        100000,
        30000,
        70000,
    )
    assert total("2026-01-31", accounts[1:]) == -30000


def test_an_overdrawn_asset_is_negative() -> None:
    assert total("2026-01-31", [account({"2026-01-31": -5000})]) == -5000


def test_foreign_balance_uses_the_latest_rate_on_or_before_the_date() -> None:
    usd = [account({"2026-01-15": 10000}, currency="USD")]
    usd_rates = {"2026-01-01": "0.92", "2026-02-01": "0.90"}
    assert total("2026-01-31", usd, USD=usd_rates) == 9200
    assert total("2026-02-01", usd, USD=usd_rates) == 9000


def test_a_rate_newer_than_the_balance_is_used() -> None:
    usd = [account({"2026-01-01": 10000}, currency="USD")]
    assert total("2026-03-01", usd, USD={"2025-12-01": "0.95", "2026-02-01": "0.90"}) == 9000


def test_missing_rate_leaves_the_account_out_and_marks_incomplete() -> None:
    accounts = [
        account({"2026-01-31": 10000}),
        account({"2026-01-31": 10000}, currency="USD", account_id=2),
    ]
    result = net_worth(D("2026-01-31"), "EUR", accounts, rates(USD={"2026-02-01": "0.9"}))
    assert (result.net_minor, result.incomplete) == (10000, ["USD"])
    missing = next(line for line in result.lines if line.account_id == 2)
    assert (missing.rate, missing.value_minor) == (None, None)


def test_an_account_without_a_balance_yet_is_not_incomplete() -> None:
    accounts = [account({"2026-02-01": 10000}, currency="USD")]
    result = net_worth(D("2026-01-31"), "EUR", accounts, {})
    assert (result.net_minor, result.incomplete, result.lines) == (0, [], [])


def test_ties_round_half_away_from_zero() -> None:
    assert (
        total("2026-01-31", [account({"2026-01-31": 5}, currency="USD")], USD={"2026-01-01": "0.5"})
        == 3
    )
    assert (
        total(
            "2026-01-31", [account({"2026-01-31": -5}, currency="USD")], USD={"2026-01-01": "0.5"}
        )
        == -3
    )


def test_each_account_is_rounded_once_so_lines_add_up() -> None:
    accounts = [
        account({"2026-01-31": 1}, currency="USD"),
        account({"2026-01-31": 1}, currency="USD", account_id=2),
    ]
    result = net_worth(D("2026-01-31"), "EUR", accounts, rates(USD={"2026-01-01": "0.5"}))
    assert [line.value_minor for line in result.lines] == [1, 1]
    assert result.net_minor == 2


def test_currencies_with_different_minor_units() -> None:
    kwd = [account({"2026-01-31": 1000}, currency="KWD")]  # 1.000 KWD
    assert total("2026-01-31", kwd, KWD={"2026-01-01": "3"}) == 300
    jpy = [account({"2026-01-31": 1000}, currency="JPY")]
    assert total("2026-01-31", jpy, JPY={"2026-01-01": "0.0061"}) == 610
    eur_in_jpy = [account({"2026-01-31": 100})]  # 1.00 EUR, base JPY
    assert total("2026-01-31", eur_in_jpy, base="JPY", EUR={"2026-01-01": "161.5"}) == 162


def test_largest_amount_times_longest_rate_is_exact_before_rounding() -> None:
    rate = "1." + "0" * 37 + "1"  # 40 characters
    big = [account({"2026-01-31": 10**15}, currency="USD")]
    # 10^13 USD * (1 + 10^-38) = 10^13 + 10^-25 EUR: rounds to exactly 10^15 minor units.
    assert total("2026-01-31", big, USD={"2026-01-01": rate}) == 10**15
    # 0.01 USD at 0.4999...9 = 0.004999...9 EUR: just under half a cent, so 0.00.
    # At Decimal's default 28 digits the product would round up to 0.005 first, then to 0.01.
    almost_half = "0.4" + "9" * 37  # 40 characters
    small = [account({"2026-01-31": 1}, currency="USD")]
    assert total("2026-01-31", small, USD={"2026-01-01": almost_half}) == 0


def test_history_has_a_point_per_change_and_today() -> None:
    accounts = [
        account({"2026-01-31": 10000, "2026-03-31": 12000}),
        account({"2026-02-15": 5000}, currency="USD", account_id=2),
    ]
    usd = {"2026-02-20": "0.9"}
    points = history("EUR", accounts, rates(USD=usd), D("2026-04-10"))
    expected = ["2026-01-31", "2026-02-15", "2026-02-20", "2026-03-31", "2026-04-10"]
    assert [p.on.isoformat() for p in points] == expected
    for point in points:
        assert replace(point, started=[]) == net_worth(point.on, "EUR", accounts, rates(USD=usd))
    assert [(p.net_minor, p.incomplete) for p in points][1:3] == [(10000, ["USD"]), (14500, [])]


def test_history_ignores_future_dates_and_rates_before_the_first_balance() -> None:
    accounts = [account({"2026-01-31": 100, "2026-12-31": 200})]
    points = history("EUR", accounts, rates(USD={"2025-01-01": "1"}), D("2026-06-01"))
    assert [p.on.isoformat() for p in points] == ["2026-01-31", "2026-06-01"]


def started(accounts: list[AccountData], today: str = "2026-12-31") -> dict[str, list[str]]:
    points = history("EUR", accounts, {}, D(today))
    return {p.on.isoformat(): p.started for p in points if p.started}


def test_an_account_starts_on_its_first_balance_but_the_first_point_is_not_marked() -> None:
    accounts = [
        account({"2026-01-31": 100, "2026-03-31": 150}),
        account({"2026-02-28": 50}, account_id=2),
    ]
    assert started(accounts) == {"2026-02-28": ["Account 2"]}
    assert [p.net_minor for p in history("EUR", accounts, {}, D("2026-04-01"))] == [
        100,
        150,
        200,
        200,
    ]


def test_a_first_entry_without_a_balance_marks_the_start() -> None:
    entry = replace(account({}, account_id=2), postings=[(D("2026-02-10"), 700)])
    assert started([account({"2026-01-31": 100}), entry]) == {"2026-02-10": ["Account 2"]}


def test_accounts_starting_the_same_day_are_all_listed() -> None:
    accounts = [
        account({"2026-01-31": 1}),
        account({"2026-02-28": 2}, account_id=2),
        account({"2026-02-28": 0}, account_id=3),
    ]
    assert started(accounts) == {"2026-02-28": ["Account 2", "Account 3"]}


def test_a_start_after_today_and_money_in_transit_are_not_marked() -> None:
    transit = AccountData(None, None, AccountType.CASH, "EUR", [], [(D("2026-02-01"), 500)])
    accounts = [account({"2026-01-31": 1}), account({"2027-01-01": 9}, account_id=2), transit]
    assert started(accounts, "2026-06-01") == {}
