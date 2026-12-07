"""Flags and adjustments (#138, ADR-0015, ADR-0017): plan cases 1-13.

EUR base; fake accounts and amounts only.
"""

from datetime import date, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.test_transfer_v2 import export, restore


class Book:
    """A signed-in client with an EUR base and helpers to record facts."""

    def __init__(self, client: TestClient) -> None:
        assert client.put("/api/base-currency", json={"code": "EUR"}).status_code == 200
        self.client = client
        made = client.post("/api/categories", json={"name": "Shopping", "parent_code": "629"})
        self.shopping = made.json()["id"]

    def account(self, name: str = "Bank", kind: str = "cash", currency: str = "EUR") -> int:
        form = {"name": name, "type": kind, "currency": currency}
        return self.client.post("/api/accounts", json=form).json()["id"]

    def balance(self, account_id: int, on: str, amount: str) -> None:
        path = f"/api/accounts/{account_id}/balances/{on}"
        assert self.client.put(path, json={"amount": amount}).status_code == 200

    def entry(self, **form: Any) -> Any:
        response = self.client.post("/api/entries", json=form)
        assert response.status_code == 201, response.text
        return response.json()

    def expense(self, account_id: int, on: str, amount: str) -> None:
        self.entry(
            template="expense",
            date=on,
            account_id=account_id,
            amount=amount,
            category_id=self.shopping,
        )

    def adjust(self, account_id: int, on: str, amount: str, **extra: Any) -> Any:
        form = {"template": "adjustment", "date": on, "account_id": account_id, "amount": amount}
        return self.client.post("/api/entries", json=form | extra)

    def flags(self, account_id: int | None = None) -> list[dict[str, Any]]:
        params = {} if account_id is None else {"account_id": account_id}
        response = self.client.get("/api/flags", params=params)
        assert response.status_code == 200, response.text
        return response.json()

    def net_worths(self, first: str = "2026-02-28", last: str = "2026-04-01") -> list[str]:
        day, end = date.fromisoformat(first), date.fromisoformat(last)
        out: list[str] = []
        while day <= end:
            got = self.client.get("/api/net-worth", params={"on": day.isoformat()}).json()
            out.append(got["net_worth"])
            day += timedelta(days=1)
        return out


@pytest.fixture
def book(signed_in: TestClient) -> Book:
    return Book(signed_in)


def march(book: Book, spent: str) -> int:
    """Bank: 1000.00 on 1 Mar, 900.00 on 31 Mar, and an expense on 15 Mar."""
    bank = book.account()
    book.balance(bank, "2026-03-01", "1000.00")
    book.balance(bank, "2026-03-31", "900.00")
    book.expense(bank, "2026-03-15", spent)
    return bank


# 1. Entries explain the gap
def test_entries_that_explain_the_change_raise_no_flag(book: Book) -> None:
    march(book, "100.00")
    assert book.flags() == []


# 2. A gap they don't explain, down to 0.01
def test_an_unexplained_gap_is_flagged_with_its_dates_and_amount(book: Book) -> None:
    bank = march(book, "80.00")
    assert book.flags() == [
        {
            "account_id": bank,
            "currency": "EUR",
            "from": "2026-03-02",
            "to": "2026-03-31",
            "amount": "-20.00",
            "before": "1000.00",
            "after": "900.00",
        }
    ]


def test_a_gap_of_one_cent_is_flagged(book: Book) -> None:
    march(book, "99.99")
    [flag] = book.flags()
    assert flag["amount"] == "-0.01"


# 3. The later balance's day counts; the earlier balance's day doesn't
def test_a_posting_on_the_later_balance_day_counts_in_the_gap(book: Book) -> None:
    bank = book.account()
    book.balance(bank, "2026-03-01", "1000.00")
    book.balance(bank, "2026-03-31", "900.00")
    book.expense(bank, "2026-03-31", "100.00")
    assert book.flags() == []


def test_a_posting_on_the_earlier_balance_day_is_already_in_it(book: Book) -> None:
    bank = book.account()
    book.balance(bank, "2026-03-01", "1000.00")
    book.balance(bank, "2026-03-31", "900.00")
    book.expense(bank, "2026-03-01", "100.00")
    [flag] = book.flags()
    assert flag["amount"] == "-100.00"


# 4. The first balance
def test_the_first_balance_is_never_flagged(book: Book) -> None:
    bank = book.account()
    book.expense(bank, "2026-02-15", "30.00")
    book.balance(bank, "2026-03-01", "1000.00")
    assert book.flags() == []


# 5. Before the first entry
def test_no_flag_while_no_entry_is_on_or_before_the_later_balance(book: Book) -> None:
    bank = book.account()
    book.balance(bank, "2026-03-01", "1000.00")
    book.balance(bank, "2026-03-31", "900.00")
    book.expense(bank, "2026-04-05", "10.00")
    assert book.flags() == []


def test_once_an_entry_is_before_the_gap_an_empty_gap_is_flagged(book: Book) -> None:
    bank = book.account()
    book.expense(bank, "2026-02-15", "10.00")
    book.balance(bank, "2026-03-01", "1000.00")
    book.balance(bank, "2026-03-31", "900.00")
    [flag] = book.flags()
    assert flag["amount"] == "-100.00"


# 6. Roles: valuation accounts never; cash and every debt always
@pytest.mark.parametrize(
    ("kind", "flagged"),
    [
        ("investment", False),
        ("pension", False),
        ("property", False),
        ("other_asset", False),
        ("wallet", False),
        ("vehicle", False),
        ("cash", True),
        ("loan", True),
        ("mortgage", True),
        ("credit_card", True),
        ("other_liability", True),
    ],
)
def test_only_cash_and_debts_are_flagged(book: Book, kind: str, flagged: bool) -> None:
    account = book.account(kind=kind)
    book.balance(account, "2026-03-01", "1000.00")
    book.balance(account, "2026-03-31", "900.00")
    book.expense(account, "2026-03-15", "1.00")
    assert len(book.flags()) == (1 if flagged else 0)


@pytest.mark.parametrize(("paid", "flags"), [("500.00", []), ("400.00", ["-100.00"])])
def test_a_loan_counts_what_is_owed(book: Book, paid: str, flags: list[str]) -> None:
    bank, loan = book.account(), book.account("Loan", "loan")
    book.balance(loan, "2026-03-01", "10000.00")
    book.balance(loan, "2026-03-31", "9500.00")
    book.entry(
        template="transfer",
        date="2026-03-15",
        account_id=bank,
        amount=paid,
        to_account_id=loan,
    )
    assert [f["amount"] for f in book.flags(loan)] == flags


# 7. Three balances, two gaps, oldest first
def test_each_gap_is_worked_out_on_its_own_oldest_first(book: Book) -> None:
    bank = march(book, "80.00")
    book.balance(bank, "2026-04-30", "850.00")
    book.expense(bank, "2026-04-10", "40.00")
    flags = book.flags(bank)
    assert [(f["from"], f["to"], f["amount"]) for f in flags] == [
        ("2026-03-02", "2026-03-31", "-20.00"),
        ("2026-04-01", "2026-04-30", "-10.00"),
    ]


def test_the_account_filter_and_order_across_accounts(book: Book) -> None:
    bank = march(book, "80.00")
    card = book.account("Card", "credit_card")
    book.balance(card, "2026-02-01", "100.00")
    book.balance(card, "2026-02-28", "150.00")
    book.expense(card, "2026-02-10", "20.00")
    assert [f["account_id"] for f in book.flags()] == [card, bank]
    assert [f["account_id"] for f in book.flags(bank)] == [bank]


# 8. Another currency needs no rate
def test_a_usd_account_is_flagged_in_usd_without_a_rate(book: Book) -> None:
    dollars = book.account("Dollars", currency="USD")
    book.balance(dollars, "2026-03-01", "1000.00")
    book.balance(dollars, "2026-03-31", "900.00")
    book.expense(dollars, "2026-03-15", "80.00")
    [flag] = book.flags()
    assert (flag["currency"], flag["amount"]) == ("USD", "-20.00")


# 9. Working out flags changes no figure
def test_net_worth_is_the_same_with_and_without_flags(book: Book) -> None:
    march(book, "80.00")
    before = book.net_worths()
    assert book.flags() != []
    assert book.net_worths() == before


# 10. An adjustment against Unexplained changes
def test_an_adjustment_clears_the_flag_and_leaves_net_worth_unchanged(book: Book) -> None:
    bank = march(book, "80.00")
    before = book.net_worths()
    response = book.adjust(bank, "2026-03-31", "-20.00", note="Not found")
    assert response.status_code == 201, response.text
    made = response.json()
    assert (made["template"], made["amount"], made["category_id"]) == (
        "adjustment",
        "-20.00",
        None,
    )
    postings = {(p["account_id"], p["system_code"], p["amount"]) for p in made["postings"]}
    assert postings == {(bank, None, "-20.00"), (None, "117", "20.00")}
    assert book.flags() == []
    assert book.net_worths() == before


# 11. Against a category; on a loan
def test_an_adjustment_can_go_to_a_category(book: Book) -> None:
    bank = march(book, "80.00")
    made = book.adjust(bank, "2026-03-31", "-20.00", category_id=book.shopping).json()
    postings = {(p["account_id"], p["category_id"], p["amount"]) for p in made["postings"]}
    assert postings == {(bank, None, "-20.00"), (None, book.shopping, "20.00")}
    assert made["category_id"] == book.shopping


def test_a_positive_adjustment_on_a_loan_raises_what_is_owed(book: Book) -> None:
    loan = book.account("Loan", "loan")
    book.balance(loan, "2026-03-01", "10000.00")
    made = book.adjust(loan, "2026-03-15", "100.00").json()
    assert made["amount"] == "100.00"
    postings = {(p["account_id"], p["system_code"], p["amount"]) for p in made["postings"]}
    assert postings == {(loan, None, "-100.00"), (None, "117", "100.00")}
    line = book.client.get("/api/net-worth", params={"on": "2026-03-15"}).json()["lines"][0]
    assert line["value"] == "10100.00"


def test_an_adjustment_is_edited_like_any_entry(book: Book) -> None:
    bank = march(book, "80.00")
    made = book.adjust(bank, "2026-03-31", "-10.00").json()
    form = {"template": "adjustment", "date": "2026-03-31", "account_id": bank, "amount": "-20.00"}
    response = book.client.put(f"/api/entries/{made['id']}", json=form)
    assert response.status_code == 200, response.text
    assert book.flags() == []


# 12. Refused adjustments
@pytest.mark.parametrize(
    ("amount", "account_id"), [("0", None), ("0.00", None), ("-20.001", None), ("-20.00", 999)]
)
def test_a_zero_or_too_precise_adjustment_or_no_account_is_refused(
    book: Book, amount: str, account_id: int | None
) -> None:
    bank = march(book, "80.00")
    response = book.adjust(account_id or bank, "2026-03-31", amount)
    assert response.status_code == 422
    assert book.flags() != []


def test_an_adjustment_to_another_account_is_refused(book: Book) -> None:
    bank, other = march(book, "80.00"), book.account("Savings")
    assert book.adjust(bank, "2026-03-31", "-20.00", to_account_id=other).status_code == 422


# 13. Export and import
def test_export_and_import_round_trip_an_adjustment(book: Book) -> None:
    bank = march(book, "80.00")
    assert book.adjust(bank, "2026-03-31", "-20.00").status_code == 201
    loan = book.account("Loan", "loan")
    assert book.adjust(loan, "2026-03-31", "100.00", category_id=book.shopping).is_success
    before = export(book.client)
    assert {e["template"] for e in before["entries"]} == {"expense", "adjustment"}
    assert restore(book.client, before).status_code == 204
    assert export(book.client) == before
