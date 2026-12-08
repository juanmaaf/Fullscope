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


# A liability with records becomes a person, and back (#211): stored balances are negated


def switch(book: Book, account_id: int, to: str) -> Any:
    return book.client.patch(f"/api/accounts/{account_id}", json={"type": to})


def stored(book: Book, account_id: int) -> list[tuple[str, str]]:
    got = book.client.get(f"/api/accounts/{account_id}/balances").json()
    return sorted((b["date"], b["amount"]) for b in got)


def test_a_liability_with_a_balance_becomes_a_person(book: Book) -> None:
    bank = book.account()
    book.balance(bank, "2026-03-01", "5000.00")
    debt = book.account("Ana", "other_liability")
    book.balance(debt, "2026-03-01", "2000.00")
    before = book.net_worths()
    assert switch(book, debt, "person").status_code == 200
    assert stored(book, debt) == [("2026-03-01", "-2000.00")]
    assert worth(book, "2026-03-01") == ("5000.00", "2000.00", "3000.00")
    assert book.net_worths() == before


def test_a_payment_after_the_balance_still_lowers_the_debt(book: Book) -> None:
    bank = book.account()
    book.balance(bank, "2026-03-01", "5000.00")
    debt = book.account("Ana", "other_liability")
    book.balance(debt, "2026-03-01", "2000.00")
    book.entry(
        template="transfer", date="2026-03-10", account_id=bank, to_account_id=debt, amount="500.00"
    )
    book.balance(debt, "2026-03-31", "1200.00")  # 300.00 less owed than the entries say
    before = book.net_worths()
    gap = {"from": "2026-03-02", "to": "2026-03-31", "amount": "-300.00"}
    gap |= {"before": "2000.00", "after": "1200.00"}
    assert [{k: f[k] for k in gap} for f in book.flags(debt)] == [gap]
    assert switch(book, debt, "person").status_code == 200
    assert listed(book, "Ana", "2026-03-20") == {"date": "2026-03-10", "amount": "-1500.00"}
    assert book.net_worths() == before
    # The same flag, in a person's sign: an adjustment of the amount still settles it
    gap |= {"amount": "300.00", "before": "-2000.00", "after": "-1200.00"}
    assert [{k: f[k] for k in gap} for f in book.flags(debt)] == [gap]
    assert book.adjust(debt, "2026-03-31", "300.00").status_code == 201
    assert book.flags(debt) == []


def test_a_liability_with_only_entries_becomes_a_person(book: Book) -> None:
    bank = book.account()
    book.balance(bank, "2026-03-01", "5000.00")
    debt = book.account("Ana", "other_liability")
    book.entry(
        template="transfer", date="2026-03-10", account_id=debt, to_account_id=bank, amount="300.00"
    )
    before = book.net_worths()
    assert switch(book, debt, "person").status_code == 200
    assert stored(book, debt) == []
    assert book.net_worths() == before


def test_a_person_you_owe_becomes_a_liability(book: Book) -> None:
    bank = book.account()
    book.balance(bank, "2026-03-01", "5000.00")
    bea = book.account("Bea", "person")
    book.balance(bea, "2026-03-01", "-300.00")
    book.balance(bea, "2026-03-20", "0.00")
    before = book.net_worths()
    assert switch(book, bea, "other_liability").status_code == 200
    assert stored(book, bea) == [("2026-03-01", "300.00"), ("2026-03-20", "0.00")]
    assert book.net_worths() == before


def test_a_person_who_owes_you_cant_become_a_liability(book: Book) -> None:
    bea = book.account("Bea", "person")
    book.balance(bea, "2026-03-01", "-300.00")
    book.balance(bea, "2026-03-20", "50.00")
    before = book.net_worths()
    response = switch(book, bea, "other_liability")
    assert response.status_code == 422
    assert "owes you" in response.json()["detail"]
    assert stored(book, bea) == [("2026-03-01", "-300.00"), ("2026-03-20", "50.00")]
    assert listed(book, "Bea", "2026-03-20")["amount"] == "50.00"
    assert book.net_worths() == before


def test_a_person_who_owes_you_by_entries_alone_cant_become_a_liability(book: Book) -> None:
    bank = book.account()
    bea = book.account("Bea", "person")
    book.balance(bank, "2026-03-01", "100.00")
    book.balance(bea, "2026-03-01", "0.00")
    book.entry(
        template="transfer", date="2026-03-02", account_id=bank, to_account_id=bea, amount="30.00"
    )
    book.entry(
        template="transfer", date="2026-03-05", account_id=bea, to_account_id=bank, amount="30.00"
    )
    response = switch(book, bea, "other_liability")
    assert response.status_code == 422
    assert "owes you" in response.json()["detail"]
    assert stored(book, bea) == [("2026-03-01", "0.00")]


def test_a_liability_with_records_still_cant_become_a_bank_account(book: Book) -> None:
    debt = book.account("Ana", "other_liability")
    book.balance(debt, "2026-03-01", "2000.00")
    assert switch(book, debt, "cash").status_code == 422
    assert stored(book, debt) == [("2026-03-01", "2000.00")]


def test_a_record_in_a_closed_month_needs_confirmation(book: Book) -> None:
    debt = book.account("Ana", "other_liability")
    book.balance(debt, "2026-03-01", "2000.00")
    assert book.client.put("/api/close", json={"through": "2026-03-31"}).status_code == 200
    assert switch(book, debt, "person").status_code == 409
    assert stored(book, debt) == [("2026-03-01", "2000.00")]
    path = f"/api/accounts/{debt}"
    confirmed = book.client.patch(path, json={"type": "person"}, params={"confirm_closed": "true"})
    assert confirmed.status_code == 200
    assert stored(book, debt) == [("2026-03-01", "-2000.00")]
