"""Wallet and cash count (#160, ADR-0017): plan cases 1-10.

EUR base; fake accounts and amounts only.
"""

from typing import Any

import pytest

from tests.test_flags import Book


@pytest.fixture
def book(signed_in: Any) -> Book:
    return Book(signed_in)


def spending(book: Book, account_id: int | None = None) -> list[dict[str, Any]]:
    params = {} if account_id is None else {"account_id": account_id}
    response = book.client.get("/api/cash-spending", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def withdraw(book: Book, bank: int, wallet: int, on: str, amount: str) -> None:
    book.entry(template="transfer", date=on, account_id=bank, to_account_id=wallet, amount=amount)


def wallet_and_bank(book: Book, kind: str = "wallet") -> tuple[int, int]:
    return book.account("Wallet", kind), book.account("Bank")


# 1. Spending is the counts' difference less what came in
def test_spending_between_two_counts(book: Book) -> None:
    wallet, bank = wallet_and_bank(book)
    book.balance(wallet, "2026-03-01", "100.00")
    book.balance(wallet, "2026-03-31", "60.00")
    withdraw(book, bank, wallet, "2026-03-10", "50.00")
    assert spending(book) == [
        {
            "account_id": wallet,
            "currency": "EUR",
            "from": "2026-03-02",
            "to": "2026-03-31",
            "amount": "90.00",
            "before": "100.00",
            "after": "60.00",
        }
    ]
    assert book.flags() == []


# 2. A surplus reduces spending
def test_a_surplus_is_negative_spending(book: Book) -> None:
    wallet, bank = wallet_and_bank(book)
    book.balance(wallet, "2026-03-01", "100.00")
    book.balance(wallet, "2026-03-31", "120.00")
    withdraw(book, bank, wallet, "2026-03-10", "10.00")
    assert [line["amount"] for line in spending(book)] == ["-10.00"]


# 3. A count equal to what the entries leave
def test_a_count_the_entries_explain_has_no_line(book: Book) -> None:
    wallet, bank = wallet_and_bank(book)
    book.balance(wallet, "2026-03-01", "100.00")
    book.balance(wallet, "2026-03-31", "150.00")
    withdraw(book, bank, wallet, "2026-03-10", "50.00")
    assert spending(book) == []


# 4. Only one count: opening net worth (ADR-0015 row 1)
def test_one_count_has_no_line(book: Book) -> None:
    wallet, bank = wallet_and_bank(book)
    book.balance(wallet, "2026-03-01", "100.00")
    withdraw(book, bank, wallet, "2026-03-10", "50.00")
    assert spending(book) == []


# 5. No entry on or before the later count: unexplained changes (ADR-0015 row 2)
def test_no_entry_yet_has_no_line(book: Book) -> None:
    wallet, bank = wallet_and_bank(book)
    book.balance(wallet, "2026-03-01", "100.00")
    book.balance(wallet, "2026-03-31", "60.00")
    withdraw(book, bank, wallet, "2026-04-02", "50.00")
    assert spending(book) == []


# 6. An entry on the earlier count's day is already in that count (end of day)
def test_an_entry_on_the_earlier_count_day_is_not_in_the_period(book: Book) -> None:
    wallet, bank = wallet_and_bank(book)
    book.balance(wallet, "2026-03-01", "100.00")
    book.balance(wallet, "2026-03-31", "60.00")
    withdraw(book, bank, wallet, "2026-03-01", "50.00")
    assert [line["amount"] for line in spending(book)] == ["40.00"]


# 7. A currency with no decimals
def test_a_yen_wallet(book: Book) -> None:
    wallet = book.account("Yen", "wallet", "JPY")
    bank = book.account("Yen bank", "cash", "JPY")
    withdraw(book, bank, wallet, "2026-02-20", "1000")
    book.balance(wallet, "2026-03-01", "5000")
    book.balance(wallet, "2026-03-31", "3200")
    assert [line["amount"] for line in spending(book)] == ["1800"]


def gaps_then_wallet(book: Book) -> tuple[int, list[dict[str, Any]], list[str]]:
    """A cash account with two gaps: its flags and net worths, before it becomes a wallet."""
    cash, bank = wallet_and_bank(book, "cash")
    book.balance(cash, "2026-03-01", "100.00")
    withdraw(book, bank, cash, "2026-03-10", "50.00")
    book.balance(cash, "2026-03-15", "120.00")
    book.balance(cash, "2026-03-31", "70.00")
    flags, net_worths = book.flags(), book.net_worths()
    assert [flag["amount"] for flag in flags] == ["-30.00", "-50.00"]
    response = book.client.patch(f"/api/accounts/{cash}", json={"type": "wallet"})
    assert response.status_code == 200, response.text
    return cash, flags, net_worths


# 8. A cash account retyped: gaps become spending, net worth unchanged to the cent
def test_retyping_turns_gaps_into_spending(book: Book) -> None:
    cash, flags, net_worths = gaps_then_wallet(book)
    assert book.flags() == []
    assert spending(book, cash) == [flag | {"amount": flag["amount"][1:]} for flag in flags]
    assert book.net_worths() == net_worths


# 9. A wallet never blocks closing a month
def test_a_wallet_never_blocks_a_close(book: Book) -> None:
    gaps_then_wallet(book)
    assert book.client.put("/api/close", json={"through": "2026-03-31"}).status_code == 200


# 10. Retyping back brings the gaps back: nothing is stored
def test_retyping_back_brings_the_gaps_back(book: Book) -> None:
    cash, flags, _ = gaps_then_wallet(book)
    assert book.client.patch(f"/api/accounts/{cash}", json={"type": "cash"}).status_code == 200
    assert book.flags() == flags
    assert spending(book) == []
