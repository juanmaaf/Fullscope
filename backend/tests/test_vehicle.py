"""Vehicle depreciation (#165, ADR-0022): plan cases 1-10.

EUR base; fake accounts and amounts only.
"""

from typing import Any

import pytest

from tests.test_flags import Book


@pytest.fixture
def book(signed_in: Any) -> Book:
    return Book(signed_in)


def depreciation(book: Book, account_id: int | None = None) -> list[dict[str, Any]]:
    params = {} if account_id is None else {"account_id": account_id}
    response = book.client.get("/api/depreciation", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def amounts(book: Book) -> list[str]:
    return [line["amount"] for line in depreciation(book)]


def car(book: Book, *values: tuple[str, str], currency: str = "EUR") -> int:
    vehicle = book.account("Car", "vehicle", currency)
    for on, amount in values:
        book.balance(vehicle, on, amount)
    return vehicle


def transfer(book: Book, source: int, target: int, on: str, amount: str) -> None:
    book.entry(template="transfer", date=on, account_id=source, to_account_id=target, amount=amount)


def statement(book: Book, month: str) -> dict[str, str]:
    got = book.client.get("/api/statement", params={"month": month}).json()
    return {line["code"]: line["total"] for line in got["expenses"]}


# 1. A fall with no entries at all is depreciation, not unexplained changes
def test_a_fall_with_no_entries(book: Book) -> None:
    vehicle = car(book, ("2026-01-31", "20000.00"), ("2026-02-28", "19400.00"))
    assert depreciation(book) == [
        {
            "account_id": vehicle,
            "currency": "EUR",
            "from": "2026-02-01",
            "to": "2026-02-28",
            "amount": "600.00",
            "before": "20000.00",
            "after": "19400.00",
        }
    ]


# 2. A rise lowers it
def test_a_rise_is_negative(book: Book) -> None:
    car(book, ("2026-01-31", "19400.00"), ("2026-02-28", "19500.00"))
    assert amounts(book) == ["-100.00"]


# 3-4. One value, or two equal values: nothing
def test_one_value_has_no_line(book: Book) -> None:
    car(book, ("2026-01-31", "20000.00"))
    assert depreciation(book) == []


def test_equal_values_have_no_line(book: Book) -> None:
    car(book, ("2026-01-31", "20000.00"), ("2026-02-28", "20000.00"))
    assert depreciation(book) == []


# 5. Bought with a transfer: only the fall after it counts, in the later value's month
def test_a_purchase_then_a_fall(book: Book) -> None:
    bank = book.account()
    vehicle = car(book)
    transfer(book, bank, vehicle, "2026-01-10", "25000.00")
    book.balance(vehicle, "2026-01-10", "25000.00")
    book.balance(vehicle, "2026-03-31", "24000.00")
    assert amounts(book) == ["1000.00"]
    assert statement(book, "2026-03") == {"681": "1000.00"}
    assert statement(book, "2026-02") == {}


# 6. Sold below or above the last value
@pytest.mark.parametrize(("price", "expected"), [("4000.00", "1000.00"), ("6000.00", "-1000.00")])
def test_a_sale(book: Book, price: str, expected: str) -> None:
    bank = book.account()
    vehicle = car(book, ("2026-01-31", "5000.00"))
    transfer(book, vehicle, bank, "2026-02-15", price)
    book.balance(vehicle, "2026-02-15", "0.00")
    assert amounts(book) == [expected]


# 7. A year between two values counts in the later value's month
def test_a_year_counts_in_the_later_month(book: Book) -> None:
    car(book, ("2026-01-31", "20000.00"), ("2027-01-31", "17000.00"))
    assert statement(book, "2026-12") == {}
    assert statement(book, "2027-01") == {"681": "3000.00"}


# 8. A currency with no decimals
def test_a_yen_vehicle(book: Book) -> None:
    car(book, ("2026-01-31", "2000000"), ("2026-02-28", "1850000"), currency="JPY")
    assert amounts(book) == ["150000"]


# 9. An "Other asset" retyped: net worth unchanged to the cent; retyped back, as before
def test_retyping_an_other_asset(book: Book) -> None:
    other = car(book)
    book.client.patch(f"/api/accounts/{other}", json={"type": "other_asset"})
    book.balance(other, "2026-03-01", "20000.00")
    book.balance(other, "2026-03-15", "19700.00")
    book.balance(other, "2026-03-31", "19500.00")
    net_worths = book.net_worths()
    assert depreciation(book) == []
    assert book.client.patch(f"/api/accounts/{other}", json={"type": "vehicle"}).status_code == 200
    assert amounts(book) == ["300.00", "200.00"]
    assert book.net_worths() == net_worths
    assert (
        book.client.patch(f"/api/accounts/{other}", json={"type": "other_asset"}).status_code == 200
    )
    assert depreciation(book) == []
    assert book.net_worths() == net_worths


# 10. A vehicle never has flags and never blocks closing a month
def test_a_vehicle_never_blocks_a_close(book: Book) -> None:
    bank = book.account()
    vehicle = car(book, ("2026-03-01", "20000.00"))
    transfer(book, bank, vehicle, "2026-03-05", "100.00")
    book.balance(vehicle, "2026-03-31", "19000.00")
    assert book.flags() == []
    assert book.client.put("/api/close", json={"through": "2026-03-31"}).status_code == 200
