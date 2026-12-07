"""Closing a month (#139, ADR-0017): plan cases 1-9.

A soft lock: a change dated on or before the closed date needs ?confirm_closed=true, else 409
`closed_month`. EUR base; fake data only.
"""

from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from tests.fake_caixabank import movement
from tests.test_flags import Book
from tests.test_imports_transfers import Import, into, out, transfer

CONFIRM = {"confirm_closed": "true"}


@pytest.fixture
def book(signed_in: TestClient) -> Book:
    return Book(signed_in)


def close(book: Book, through: str | None) -> httpx2.Response:
    return book.client.put("/api/close", json={"through": through})


def closed(book: Book, through: str = "2026-03-31") -> None:
    response = close(book, through)
    assert response.status_code == 200, response.text


def asks(response: httpx2.Response) -> bool:
    """True when the change was refused for touching a closed month."""
    if response.status_code != 409:
        return False
    assert response.json()["detail"] == {"code": "closed_month", "closed_through": "2026-03-31"}
    return True


def expense_form(book: Book, account_id: int, on: str) -> dict[str, Any]:
    return {
        "template": "expense",
        "date": on,
        "account_id": account_id,
        "amount": "10.00",
        "category_id": book.shopping,
    }


# 1. Close and read back; only a month's last day
def test_closing_stores_the_date(book: Book) -> None:
    assert book.client.get("/api/close").json() == {"closed_through": None}
    closed(book)
    assert book.client.get("/api/close").json() == {"closed_through": "2026-03-31"}


@pytest.mark.parametrize("through", ["2026-03-30", "2026-02-27", "2026-04-01"])
def test_a_date_that_isnt_a_months_last_day_is_refused(book: Book, through: str) -> None:
    assert close(book, through).status_code == 422


def test_february_closes_on_its_last_day(book: Book) -> None:
    assert close(book, "2028-02-29").status_code == 200  # a leap year


# 2. Flags block closing their month
def gap(book: Book, first: str, second: str) -> int:
    """A bank with an entry before `first`, and balances on both days that don't add up."""
    bank = book.account()
    book.expense(bank, "2026-01-15", "10.00")
    book.balance(bank, first, "1000.00")
    book.balance(bank, second, "900.00")
    return bank


def test_a_flag_starting_in_the_month_refuses_the_close(book: Book) -> None:
    bank = gap(book, "2026-03-14", "2026-04-05")
    response = close(book, "2026-03-31")
    assert response.status_code == 409
    [flag] = response.json()["detail"]["flags"]
    assert (flag["account_id"], flag["from"], flag["to"]) == (bank, "2026-03-15", "2026-04-05")
    assert book.client.get("/api/close").json() == {"closed_through": None}


def test_a_flag_starting_after_the_month_does_not(book: Book) -> None:
    gap(book, "2026-03-31", "2026-04-30")
    closed(book)


def test_an_adjustment_lets_the_close_go_through(book: Book) -> None:
    bank = gap(book, "2026-03-14", "2026-04-05")
    assert book.adjust(bank, "2026-04-05", "-100.00").status_code == 201
    closed(book)


def test_closing_april_with_march_open_checks_march_too(book: Book) -> None:
    gap(book, "2026-03-14", "2026-03-20")
    assert close(book, "2026-04-30").status_code == 409


# 3. Entries
def test_an_entry_in_a_closed_month_asks_on_create_edit_and_delete(book: Book) -> None:
    bank = book.account()
    made = book.entry(**expense_form(book, bank, "2026-03-31"))
    closed(book)
    path = f"/api/entries/{made['id']}"
    form = expense_form(book, bank, "2026-03-31") | {"amount": "20.00"}
    assert asks(book.client.post("/api/entries", json=form))
    assert book.client.post("/api/entries", json=form, params=CONFIRM).status_code == 201
    assert asks(book.client.put(path, json=form))
    assert book.client.put(path, json=form, params=CONFIRM).status_code == 200
    assert asks(book.client.delete(path))
    assert book.client.delete(path, params=CONFIRM).status_code == 204


def test_an_entry_after_the_closed_month_never_asks(book: Book) -> None:
    bank = book.account()
    closed(book)
    form = expense_form(book, bank, "2026-04-01")
    made = book.client.post("/api/entries", json=form)
    assert made.status_code == 201
    path = f"/api/entries/{made.json()['id']}"
    assert book.client.put(path, json=form | {"amount": "20.00"}).status_code == 200
    assert book.client.delete(path).status_code == 204


@pytest.mark.parametrize(
    ("before", "after"), [("2026-04-01", "2026-03-31"), ("2026-03-31", "2026-04-01")]
)
def test_moving_an_entry_into_or_out_of_a_closed_month_asks(
    book: Book, before: str, after: str
) -> None:
    bank = book.account()
    made = book.entry(**expense_form(book, bank, before))
    closed(book)
    path = f"/api/entries/{made['id']}"
    assert asks(book.client.put(path, json=expense_form(book, bank, after)))


# 4. Balances
def test_a_balance_in_a_closed_month_asks_on_put_and_delete(book: Book) -> None:
    bank = book.account()
    book.balance(bank, "2026-03-31", "100.00")
    closed(book)
    march, april = (f"/api/accounts/{bank}/balances/{on}" for on in ("2026-03-31", "2026-04-01"))
    assert asks(book.client.put(march, json={"amount": "200.00"}))
    assert book.client.put(march, json={"amount": "200.00"}, params=CONFIRM).status_code == 200
    assert asks(book.client.delete(march))
    assert book.client.delete(march, params=CONFIRM).status_code == 204
    assert book.client.put(april, json={"amount": "200.00"}).status_code == 200
    assert book.client.delete(april).status_code == 204


# 5. Imports
def expense_choice(book: Book, row: dict[str, Any]) -> dict[str, Any]:
    return {"row_id": row["id"], "template": "expense", "category_id": book.shopping}


def test_confirming_a_row_in_a_closed_month_asks(book: Book) -> None:
    bank = book.account()
    batch = Import(book.client, bank, out("31/03/2026", 10))
    closed(book)
    url = f"/api/imports/{batch.id}/confirm"
    body = {"rows": [expense_choice(book, batch.row())]}
    assert asks(book.client.post(url, json=body))
    assert book.client.post(url, json=body, params=CONFIRM).status_code == 200


def test_a_pair_whose_outflow_is_in_a_closed_month_asks(book: Book) -> None:
    bank, savings = book.account(), book.account("Savings")
    sent = Import(book.client, bank, out("31/03/2026", 50))
    received = Import(book.client, savings, into("02/04/2026", 50))
    closed(book)
    choice = transfer(received.row(), bank, pair_row_id=sent.row()["id"])
    assert asks(received.confirm(choice))


def test_recording_a_closing_balance_in_a_closed_month_asks(book: Book) -> None:
    bank = book.account()
    batch = Import(book.client, bank, movement("31/03/2026", value_day="31/03/2026"))
    closed(book)
    url = f"/api/imports/{batch.id}/closing-balance"
    assert asks(book.client.put(url, json={"replace": False}))
    assert book.client.put(url, json={"replace": False}, params=CONFIRM).status_code == 200


def test_undoing_an_import_with_march_data_asks(book: Book) -> None:
    bank = book.account()
    batch = Import(book.client, bank, out("31/03/2026", 10))
    assert batch.confirm(expense_choice(book, batch.row())).status_code == 200
    closed(book)
    url = f"/api/imports/{batch.id}"
    assert asks(book.client.delete(url))
    assert book.client.delete(url, params=CONFIRM).status_code == 204


def test_undoing_an_import_with_a_march_balance_asks(book: Book) -> None:
    bank = book.account()
    batch = Import(book.client, bank, movement("31/03/2026", value_day="31/03/2026"))
    url = f"/api/imports/{batch.id}"
    assert book.client.put(f"{url}/closing-balance", json={"replace": False}).status_code == 200
    closed(book)
    assert asks(book.client.delete(url))


def test_undoing_an_import_with_only_april_data_does_not_ask(book: Book) -> None:
    bank = book.account()
    batch = Import(book.client, bank, out("01/04/2026", 10))
    assert batch.confirm(expense_choice(book, batch.row())).status_code == 200
    closed(book)
    assert book.client.delete(f"/api/imports/{batch.id}").status_code == 204


# 6. Categories
def category_with_posting(book: Book, on: str) -> int:
    made = book.client.post("/api/categories", json={"name": "Old", "parent_code": "629"})
    old = made.json()["id"]
    book.entry(**expense_form(book, book.account(), on) | {"category_id": old})
    return old


@pytest.mark.parametrize(("on", "asked"), [("2026-03-31", True), ("2026-04-01", False)])
def test_merging_a_category_asks_when_it_moves_closed_postings(
    book: Book, on: str, asked: bool
) -> None:
    old = category_with_posting(book, on)
    closed(book)
    response = book.client.post(f"/api/categories/{old}/merge", json={"into": book.shopping})
    assert asks(response) is asked


@pytest.mark.parametrize(("on", "asked"), [("2026-03-31", True), ("2026-04-01", False)])
def test_moving_a_category_to_another_line_asks_the_same_way(
    book: Book, on: str, asked: bool
) -> None:
    old = category_with_posting(book, on)
    closed(book)
    response = book.client.patch(f"/api/categories/{old}", json={"parent_code": "628"})
    assert asks(response) is asked
    renamed = book.client.patch(f"/api/categories/{old}", json={"name": "Renamed"})
    assert renamed.status_code == 200  # a rename moves nothing


# 7. Accounts
def test_deleting_an_account_with_a_closed_balance_asks(book: Book) -> None:
    bank = book.account()
    book.balance(bank, "2026-03-31", "100.00")
    closed(book)
    assert asks(book.client.delete(f"/api/accounts/{bank}"))
    assert book.client.delete(f"/api/accounts/{bank}", params=CONFIRM).status_code == 204


def test_changing_the_type_of_an_account_with_closed_records_asks(book: Book) -> None:
    fund = book.account("Fund", "investment")
    book.balance(fund, "2026-03-14", "1000.00")
    closed(book)
    path = f"/api/accounts/{fund}"
    assert asks(book.client.patch(path, json={"type": "cash"}))
    assert book.client.patch(path, json={"type": "cash"}, params=CONFIRM).status_code == 200
    assert book.client.patch(path, json={"name": "Renamed"}).status_code == 200


def test_the_last_possible_date_closes_without_an_error(book: Book) -> None:
    assert close(book, "9999-12-31").status_code == 200


# 8. Reopening
@pytest.mark.parametrize("back_to", [None, "2026-02-28"])
def test_reopening_moves_the_date_back_and_march_stops_asking(
    book: Book, back_to: str | None
) -> None:
    bank = book.account()
    closed(book)
    closed_again = close(book, back_to)
    assert closed_again.status_code == 200
    assert book.client.get("/api/close").json() == {"closed_through": back_to}
    assert book.client.post("/api/entries", json=expense_form(book, bank, "2026-03-31")).is_success


def test_reopening_is_never_refused_by_flags(book: Book) -> None:
    closed(book)
    bank = book.account()
    form = expense_form(book, bank, "2026-01-10")
    assert book.client.post("/api/entries", json=form, params=CONFIRM).status_code == 201
    for on, amount in (("2026-01-14", "1000.00"), ("2026-02-05", "900.00")):
        path = f"/api/accounts/{bank}/balances/{on}"
        assert book.client.put(path, json={"amount": amount}, params=CONFIRM).is_success
    assert close(book, "2026-02-28").status_code == 200
    assert close(book, "2026-03-31").status_code == 409  # forward again: the gap counts


# 9. Upgrade: nothing closed, every write as before
def test_with_nothing_closed_no_write_asks(book: Book) -> None:
    bank = book.account()
    assert book.client.post("/api/entries", json=expense_form(book, bank, "2020-01-31")).is_success
    book.balance(bank, "2020-01-31", "1.00")
