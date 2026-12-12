"""Funds read API (#203, ADR-0018): value, cost and unrealised gain per fund on a date.

EUR base unless said; fake accounts and invented amounts only.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from fullscope.main import app
from tests.test_fund_templates import Book, bought


@pytest.fixture
def book(signed_in: Any) -> Book:
    return Book(signed_in)


def read(book: Book, on: str) -> dict[str, Any]:
    response = book.client.get("/api/funds", params={"on": on})
    assert response.status_code == 200, response.text
    return response.json()


def funds(book: Book, on: str) -> list[dict[str, Any]]:
    return read(book, on)["funds"]


def totals(book: Book, on: str) -> tuple[str, str, str]:
    found = read(book, on)["totals"]
    return found["value"], found["cost"], found["gain"]


def rate(book: Book, currency: str, on: str, value: str) -> None:
    response = book.client.put(f"/api/rates/{currency}/{on}", json={"rate": value})
    assert response.status_code == 200, response.text


def figures(book: Book, on: str) -> list[tuple[str, str, str, str]]:
    return [(f["name"], f["value"], f["cost"], f["gain"]) for f in funds(book, on)]


def test_empty_history(book: Book) -> None:
    assert funds(book, "2026-06-30") == []


def test_a_fund_before_its_first_record_is_left_out(book: Book) -> None:
    bought(book)
    assert funds(book, "2026-04-30") == []


def test_a_buy_without_a_value(book: Book) -> None:
    book.balance(book.bank, "2026-02-28", "5000.00")
    book.buy(book.fund, "2026-03-01", "1000.00")
    [fund] = funds(book, "2026-03-01")
    assert fund == {
        "account_id": book.fund,
        "name": "World fund",
        "type": "investment",
        "currency": "EUR",
        "value": "1000.00",
        "cost": "1000.00",
        "gain": "0.00",
        "value_date": None,
        "entries": [fund["entries"][0]],
        "entries_since": 1,
        "rate": None,
        "rate_date": None,
        "base": {"value": "1000.00", "cost": "1000.00", "gain": "0.00"},
    }


def test_a_value_after_a_buy(book: Book) -> None:
    book.balance(book.bank, "2026-02-28", "5000.00")
    book.buy(book.fund, "2026-03-01", "1000.00")
    book.balance(book.fund, "2026-03-31", "1050.00")
    assert figures(book, "2026-03-31") == [("World fund", "1050.00", "1000.00", "50.00")]


def test_a_buy_and_a_value_on_the_same_day(book: Book) -> None:
    book.balance(book.bank, "2026-02-28", "5000.00")
    book.buy(book.fund, "2026-03-01", "1000.00")
    book.balance(book.fund, "2026-03-01", "1000.00")  # end of day: includes the buy
    assert figures(book, "2026-03-01") == [("World fund", "1000.00", "1000.00", "0.00")]


def test_values_only(book: Book) -> None:
    book.balance(book.fund, "2026-01-31", "900.00")
    book.balance(book.fund, "2026-02-28", "950.00")
    [fund] = funds(book, "2026-02-28")
    assert (fund["value"], fund["cost"], fund["gain"]) == ("950.00", "950.00", "0.00")
    assert (fund["value_date"], fund["entries"]) == ("2026-02-28", [])


def test_a_buy_between_two_values(book: Book) -> None:
    book.balance(book.bank, "2026-01-31", "5000.00")
    book.balance(book.fund, "2026-01-31", "900.00")
    book.buy(book.fund, "2026-02-10", "100.00")
    book.balance(book.fund, "2026-02-28", "1030.00")
    assert figures(book, "2026-02-28") == [("World fund", "1030.00", "1000.00", "30.00")]


def test_between_two_values_a_later_value_does_not_count(book: Book) -> None:
    bought(book)  # buy 1,000.00 on 05-01, value 1,200.00 on 05-31
    book.buy(book.fund, "2026-06-10", "100.00")
    book.balance(book.fund, "2026-06-30", "1500.00")
    [fund] = funds(book, "2026-06-15")
    assert (fund["value"], fund["cost"], fund["gain"]) == ("1300.00", "1100.00", "200.00")
    assert (fund["value_date"], fund["entries_since"]) == ("2026-05-31", 1)


def test_a_redemption_is_traceable(book: Book) -> None:
    bought(book)
    redemption = book.redeem("2026-06-15", "300.00")  # removes 250.00 of the cost
    [fund] = funds(book, "2026-06-15")
    assert (fund["value"], fund["cost"], fund["gain"]) == ("900.00", "750.00", "150.00")
    assert fund["value_date"] == "2026-05-31"
    assert len(fund["entries"]) == 2
    assert fund["entries"][-1] == redemption["id"]


def test_rounding_stays_in_the_minor_unit(book: Book) -> None:
    book.balance(book.bank, "2026-04-30", "5000.00")
    book.buy(book.fund, "2026-05-01", "1000.00")
    book.balance(book.fund, "2026-05-31", "3000.00")
    book.redeem("2026-06-01", "100.00")  # removes 33.33, gain 66.67 realised
    assert figures(book, "2026-06-01") == [("World fund", "2900.00", "966.67", "1933.33")]


def test_a_switch_lists_both_funds(book: Book) -> None:
    bought(book)
    other = book.account("Bond fund", "investment")
    switch = book.send("switch", "2026-06-15", "600.00", to_account_id=other)
    assert switch.status_code == 201, switch.text
    assert figures(book, "2026-06-15") == [
        ("Bond fund", "600.00", "500.00", "100.00"),
        ("World fund", "600.00", "500.00", "100.00"),
    ]
    entries = {f["name"]: f["entries"] for f in funds(book, "2026-06-15")}
    assert entries["Bond fund"] == [switch.json()["id"]]


def test_pension_plans_and_yen(book: Book) -> None:
    plan = book.account("Pension plan", "pension")
    yen = book.account("Japan fund", "investment", "JPY")
    book.balance(plan, "2026-01-31", "2000.00")
    book.balance(yen, "2026-01-31", "150000")
    assert [(f["name"], f["currency"], f["value"]) for f in funds(book, "2026-01-31")] == [
        ("Japan fund", "JPY", "150000"),
        ("Pension plan", "EUR", "2000.00"),
    ]


def test_other_accounts_are_not_funds(book: Book) -> None:
    book.balance(book.bank, "2026-01-31", "5000.00")
    assert funds(book, "2026-01-31") == []


# Totals in the base currency: each fund converted as net worth does, then added up
def test_totals_without_funds(book: Book) -> None:
    found = read(book, "2026-06-30")
    assert found["totals"] == {
        "currency": "EUR",
        "value": "0.00",
        "cost": "0.00",
        "gain": "0.00",
        "incomplete": [],
    }


def test_totals_add_up_funds_and_pension_plans(book: Book) -> None:
    bought(book)  # value 1,200.00, cost 1,000.00
    plan = book.account("Pension plan", "pension")
    book.buy(plan, "2026-05-01", "500.00")
    book.balance(plan, "2026-05-31", "450.25")  # a loss of 49.75
    assert totals(book, "2026-05-31") == ("1650.25", "1500.00", "150.25")


def test_totals_count_a_value_from_its_own_day(book: Book) -> None:
    bought(book)
    assert totals(book, "2026-05-30") == ("1000.00", "1000.00", "0.00")
    assert totals(book, "2026-05-31") == ("1200.00", "1000.00", "200.00")


def dollar_fund(book: Book, bought_for: str, worth: str) -> int:
    """Bought on 05-01 and valued on 05-31, in USD."""
    dollars = book.account("Dollars", "cash", "USD")
    fund = book.account("Dollar fund", "investment", "USD")
    book.entry(
        template="transfer",
        date="2026-05-01",
        account_id=dollars,
        to_account_id=fund,
        amount=bought_for,
    )
    book.balance(fund, "2026-05-31", worth)
    return fund


def test_totals_convert_and_round_once_per_fund(book: Book) -> None:
    bought(book)
    dollar_fund(book, "100.00", "100.01")
    rate(book, "USD", "2026-05-31", "0.925")
    [dollars, euros] = funds(book, "2026-05-31")
    # Value 92.50925 -> 92.51, cost 92.50.
    assert dollars["base"] == {"value": "92.51", "cost": "92.50", "gain": "0.01"}
    assert (dollars["rate"], dollars["rate_date"]) == ("0.925", "2026-05-31")
    assert (dollars["value"], dollars["cost"], dollars["gain"]) == ("100.01", "100.00", "0.01")
    assert (euros["rate"], euros["base"]["value"]) == (None, "1200.00")
    assert totals(book, "2026-05-31") == ("1292.51", "1092.50", "200.01")


def test_a_converted_gain_is_value_minus_cost(book: Book) -> None:
    # Value 0.51, cost 0.505 -> 0.51 (half away from zero), gain 0.00. Converting the 0.01 USD
    # gain on its own would give 0.005 -> 0.01, and value - cost wouldn't match it.
    dollar_fund(book, "1.01", "1.02")
    rate(book, "USD", "2026-05-01", "0.5")
    assert totals(book, "2026-05-31") == ("0.51", "0.51", "0.00")


def test_totals_use_the_latest_rate_on_or_before_the_date(book: Book) -> None:
    dollar_fund(book, "100.00", "200.00")
    rate(book, "USD", "2026-05-01", "0.9")
    rate(book, "USD", "2026-06-10", "0.8")
    assert totals(book, "2026-06-09") == ("180.00", "90.00", "90.00")
    assert totals(book, "2026-06-10") == ("160.00", "80.00", "80.00")


def test_a_fund_without_a_rate_is_left_out_of_the_totals_and_named(book: Book) -> None:
    bought(book)
    dollar_fund(book, "100.00", "200.00")
    rate(book, "USD", "2026-06-01", "0.9")  # a later rate doesn't count
    found = read(book, "2026-05-31")
    assert found["totals"]["incomplete"] == ["USD"]
    assert totals(book, "2026-05-31") == ("1200.00", "1000.00", "200.00")
    [dollars, _] = found["funds"]
    assert (dollars["value"], dollars["base"], dollars["rate"]) == ("200.00", None, None)


def test_the_total_value_is_the_funds_part_of_net_worth(book: Book) -> None:
    bought(book)
    dollar_fund(book, "100.00", "133.33")
    rate(book, "USD", "2026-05-31", "0.9137")
    book.redeem("2026-06-15", "300.00")
    lines = book.client.get("/api/net-worth", params={"on": "2026-06-15"}).json()["lines"]
    values = {line["name"]: line["value"] for line in lines}
    for fund in funds(book, "2026-06-15"):
        assert fund["base"]["value"] == values[fund["name"]]


def test_without_a_base_currency_there_are_no_totals(signed_in: Any) -> None:
    made = signed_in.post(
        "/api/accounts", json={"name": "World fund", "type": "investment", "currency": "EUR"}
    )
    path = f"/api/accounts/{made.json()['id']}/balances/2026-01-31"
    assert signed_in.put(path, json={"amount": "900.00"}).status_code == 200
    found = signed_in.get("/api/funds", params={"on": "2026-01-31"}).json()
    assert found["totals"] is None
    assert (found["funds"][0]["value"], found["funds"][0]["base"]) == ("900.00", None)


def test_needs_a_session() -> None:
    assert TestClient(app).get("/api/funds").status_code == 401
