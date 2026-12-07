"""Balances with people, part 1: person accounts (#182, ADR-0024): plan cases 1, 6 and 7.

EUR base; fake people and amounts only.
"""

from typing import Any

import pytest

from tests.test_flags import Book


@pytest.fixture
def book(signed_in: Any) -> Book:
    return Book(signed_in)


def worth(book: Book, on: str) -> tuple[str, str, str]:
    got = book.client.get("/api/net-worth", params={"on": on}).json()
    return got["assets"], got["liabilities"], got["net_worth"]


def sides(book: Book, on: str) -> tuple[list[Any], list[Any]]:
    got = book.client.get("/api/allocation", params={"on": on}).json()

    def side(groups: list[dict[str, Any]]) -> list[Any]:
        return [(g["type"], g["value"], g["accounts"]) for g in groups]

    return side(got["assets"]), side(got["liabilities"])


def statement(book: Book, month: str) -> dict[str, str]:
    got = book.client.get("/api/statement", params={"month": month}).json()
    return {line["code"]: line["total"] for line in got["expenses"]}


def test_a_person_sits_on_552(book: Book) -> None:
    ana = book.account("Ana", "person")
    got = next(a for a in book.client.get("/api/accounts").json() if a["id"] == ana)
    assert (got["type"], got["kind"]) == ("person", "asset")
    entry = book.entry(
        template="transfer",
        date="2026-03-02",
        account_id=book.account(),
        to_account_id=ana,
        amount="1.00",
    )
    got = book.client.get(f"/api/entries/{entry['id']}").json()
    assert "552" in {p.get("code") or p.get("system_code") for p in got["postings"]}


# 1. By sign: positive, they owe you (an asset); negative, you owe them (a liability)
def test_a_person_counts_by_sign(book: Book) -> None:
    ana = book.account("Ana", "person")
    bea = book.account("Bea", "person")
    book.balance(ana, "2026-03-01", "30.00")
    book.balance(bea, "2026-03-01", "-20.00")
    assert worth(book, "2026-03-01") == ("30.00", "20.00", "10.00")
    assert sides(book, "2026-03-01") == (
        [("person", "30.00", ["Ana"])],
        [("person", "20.00", ["Bea"])],
    )
    book.balance(ana, "2026-03-02", "-5.00")
    assert worth(book, "2026-03-02") == ("0.00", "25.00", "-25.00")


def test_a_loan_to_a_person_leaves_net_worth_as_it_was(book: Book) -> None:
    bank = book.account()
    ana = book.account("Ana", "person")
    book.balance(bank, "2026-03-01", "100.00")
    book.entry(
        template="transfer", date="2026-03-02", account_id=bank, to_account_id=ana, amount="30.00"
    )
    assert worth(book, "2026-03-02") == ("100.00", "0.00", "100.00")
    assert sides(book, "2026-03-02")[0] == [
        ("cash", "70.00", ["Bank"]),
        ("person", "30.00", ["Ana"]),
    ]


# 6. Ana paid 25.00 for my dinner: an expense paid from Ana's account
def test_a_person_paying_for_me_is_what_i_owe(book: Book) -> None:
    ana = book.account("Ana", "person")
    book.expense(ana, "2026-03-05", "25.00")
    assert worth(book, "2026-03-05") == ("0.00", "25.00", "-25.00")
    assert statement(book, "2026-03") == {"629": "25.00"}


# 7. A 30.00 repayment from Ana (a Bizum, say) brings her to 0.00
def test_a_repayment_settles_the_balance(book: Book) -> None:
    bank = book.account()
    ana = book.account("Ana", "person")
    book.balance(bank, "2026-03-01", "100.00")
    book.entry(
        template="transfer", date="2026-03-02", account_id=bank, to_account_id=ana, amount="30.00"
    )
    book.entry(
        template="transfer", date="2026-03-09", account_id=ana, to_account_id=bank, amount="30.00"
    )
    assert worth(book, "2026-03-09") == ("100.00", "0.00", "100.00")
    lines = book.client.get("/api/net-worth", params={"on": "2026-03-09"}).json()["lines"]
    assert [(ln["name"], ln["kind"], ln["value"]) for ln in lines] == [
        ("Ana", "asset", "0.00"),
        ("Bank", "asset", "100.00"),
    ]


def test_a_recorded_balance_that_misses_the_entries_is_flagged(book: Book) -> None:
    ana = book.account("Ana", "person")
    book.balance(ana, "2026-03-01", "0.00")
    book.expense(ana, "2026-03-05", "25.00")
    book.balance(ana, "2026-03-10", "-20.00")  # "Ana says it's 20"
    assert [f["amount"] for f in book.flags(ana)] == ["5.00"]


def listed(book: Book, name: str, on: str = "2026-03-31") -> Any:
    got = book.client.get("/api/accounts", params={"on": on}).json()
    return next(a["latest_balance"] for a in got if a["name"] == name)


# Accounts lists what a person owes now, entries included, as net worth counts it
def test_the_list_counts_entries_with_no_balance(book: Book) -> None:
    bank = book.account()
    ana = book.account("Ana", "person")
    book.entry(
        template="transfer", date="2026-03-02", account_id=bank, to_account_id=ana, amount="30.00"
    )
    assert listed(book, "Ana") == {"date": "2026-03-02", "amount": "30.00"}
    assert listed(book, "Ana", on="2026-03-01") is None


def test_the_list_counts_entries_after_a_balance(book: Book) -> None:
    bea = book.account("Bea", "person")
    book.balance(bea, "2026-03-01", "0.00")
    book.expense(bea, "2026-03-05", "25.00")
    assert listed(book, "Bea") == {"date": "2026-03-05", "amount": "-25.00"}
    assert listed(book, "Bea", on="2026-03-04") == {"date": "2026-03-01", "amount": "0.00"}
