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


def funds(book: Book, on: str) -> list[dict[str, Any]]:
    response = book.client.get("/api/funds", params={"on": on})
    assert response.status_code == 200, response.text
    return response.json()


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
    assert fund["value_date"] == "2026-05-31"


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


def test_needs_a_session() -> None:
    assert TestClient(app).get("/api/funds").status_code == 401
