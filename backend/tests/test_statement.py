"""Monthly income statement (#163, ADR-0020, ADR-0021): plan cases 1-13.

EUR base; fake accounts and amounts only.
"""

from datetime import date
from typing import Any

import pytest

from fullscope.journal.chart import TRANSIT, Kind, system_account
from fullscope.statement import core
from tests.test_flags import Book


class Statement(Book):
    def category(self, name: str, parent: str) -> int:
        made = self.client.post("/api/categories", json={"name": name, "parent_code": parent})
        return made.json()["id"]

    def post(self, template: str, account: int, on: str, amount: str, category: int) -> None:
        self.entry(
            template=template, date=on, account_id=account, amount=amount, category_id=category
        )

    def month(self, month: str) -> dict[str, Any]:
        response = self.client.get("/api/statement", params={"month": month})
        assert response.status_code == 200, response.text
        return response.json()

    def lines(self, month: str) -> dict[str, str]:
        got = self.month(month)
        return {line["code"]: line["total"] for line in got["income"] + got["expenses"]}

    def totals(self, month: str) -> tuple[str, str, str]:
        got = self.month(month)
        return got["total_income"], got["total_expenses"], got["result"]


@pytest.fixture
def book(signed_in: Any) -> Statement:
    return Statement(signed_in)


# 1. Empty month
def test_an_empty_month(book: Statement) -> None:
    got = book.month("2026-03")
    assert (got["income"], got["expenses"], got["missing"]) == ([], [], [])
    assert book.totals("2026-03") == ("0.00", "0.00", "0.00")


# 2. Income, expenses and the result
def test_salary_and_two_expenses(book: Statement) -> None:
    bank = book.account()
    salary, food = book.category("Pay", "705"), book.category("Food", "602")
    book.post("income", bank, "2026-03-01", "2000.00", salary)
    book.post("expense", bank, "2026-03-05", "150.00", food)
    book.post("expense", bank, "2026-03-20", "50.00", food)
    assert book.lines("2026-03") == {"705": "2000.00", "602": "200.00"}
    assert book.totals("2026-03") == ("2000.00", "200.00", "1800.00")


# 3. Month boundaries
def test_the_last_day_counts_in_its_month(book: Statement) -> None:
    bank, food = book.account(), book.category("Food", "602")
    book.post("expense", bank, "2026-02-28", "1.00", food)
    book.post("expense", bank, "2026-03-01", "2.00", food)
    book.post("expense", bank, "2026-03-31", "4.00", food)
    book.post("expense", bank, "2026-04-01", "8.00", food)
    assert book.lines("2026-02") == {"602": "1.00"}
    assert book.lines("2026-03") == {"602": "6.00"}
    assert book.lines("2026-04") == {"602": "8.00"}


@pytest.mark.parametrize("month", ["2026-13", "2026-00", "0000-01", "2026-3"])
def test_a_month_that_does_not_exist_is_refused(book: Statement, month: str) -> None:
    assert book.client.get("/api/statement", params={"month": month}).status_code == 422


# 4. Transfers, direct or through money in transit, count nothing
def test_a_transfer_counts_nothing(book: Statement) -> None:
    bank, savings = book.account("Bank"), book.account("Savings")
    book.entry(
        template="transfer",
        date="2026-03-05",
        account_id=bank,
        to_account_id=savings,
        amount="500.00",
    )
    assert book.lines("2026-03") == {}


def test_money_in_transit_counts_nothing() -> None:
    # 572.TR is an asset system account: the service never makes an item of it.
    found = system_account(TRANSIT)
    assert found is not None and found.kind not in (Kind.INCOME, Kind.EXPENSE)


# 5. Adjustments: to Unexplained changes nothing; to a category, its line
def test_adjustments(book: Statement) -> None:
    bank, food = book.account(), book.category("Food", "602")
    assert book.adjust(bank, "2026-03-05", "-30.00").status_code == 201
    assert book.lines("2026-03") == {}
    assert book.adjust(bank, "2026-03-06", "-20.00", category_id=food).status_code == 201
    assert book.lines("2026-03") == {"602": "20.00"}


# 6. Unrealised gains never count; realised gains are income
def test_a_funds_gain_between_balances_counts_nothing(book: Statement) -> None:
    fund, bank = book.account("Fund", "investment"), book.account()
    book.entry(
        template="transfer", date="2026-03-02", account_id=bank, to_account_id=fund, amount="100.00"
    )
    book.balance(fund, "2026-03-01", "1000.00")
    book.balance(fund, "2026-03-31", "1250.00")
    assert book.lines("2026-03") == {}


def item(line: str, kind: Kind, minor: int, currency: str = "EUR", on: int = 5) -> core.Item:
    return core.Item(line, kind, date(2026, 3, on), currency, minor, 1, None, 1, None)


def march(items: list[core.Item], rates: core.Rates | None = None) -> core.Statement:
    return core.statement(date(2026, 3, 1), date(2026, 3, 31), "EUR", items, rates or {})


def test_realised_gains_are_an_income_line() -> None:
    got = march([item("7632", Kind.INCOME, 4000)])
    assert [(line.code, line.total_minor) for line in got.income] == [("7632", 4000)]
    assert got.result_minor == 4000


# 7. Income tax withheld is an expense line
def test_income_tax_withheld_is_an_expense_line() -> None:
    got = march([item("705", Kind.INCOME, 200000), item("6300", Kind.EXPENSE, 30000)])
    assert [(line.code, line.total_minor) for line in got.expenses] == [("6300", 30000)]
    assert (got.income_minor, got.expenses_minor, got.result_minor) == (200000, 30000, 170000)


# 8. A wallet's cash spending, dated on the later count
def test_cash_spending_in_the_month_of_the_later_count(book: Statement) -> None:
    wallet, bank = book.account("Wallet", "wallet"), book.account()
    book.balance(wallet, "2026-03-01", "100.00")
    book.entry(
        template="transfer",
        date="2026-03-10",
        account_id=bank,
        to_account_id=wallet,
        amount="50.00",
    )
    book.balance(wallet, "2026-03-31", "60.00")
    assert book.lines("2026-03") == {"629.EF": "90.00"}
    [line] = book.month("2026-03")["expenses"]
    assert line["rows"][0] == {
        "entry_id": None,
        "date": "2026-03-31",
        "note": None,
        "account_id": wallet,
        "category_id": None,
        "currency": "EUR",
        "amount": "90.00",
        "rate": None,
        "base_amount": "90.00",
    }


def test_a_count_period_across_two_months_goes_to_the_later(book: Statement) -> None:
    wallet, bank = book.account("Wallet", "wallet"), book.account()
    book.entry(
        template="transfer",
        date="2026-02-10",
        account_id=bank,
        to_account_id=wallet,
        amount="100.00",
    )
    book.balance(wallet, "2026-02-20", "100.00")
    book.balance(wallet, "2026-03-05", "70.00")
    assert book.lines("2026-02") == {}
    assert book.lines("2026-03") == {"629.EF": "30.00"}


# 9-11. Each amount at its own date's rate, rounded once, half away from zero
def dollars(book: Statement, currency: str = "USD") -> tuple[int, int]:
    return book.account("Abroad", currency=currency), book.category("Food", "602")


def test_a_dollar_expense_and_its_refund(book: Statement) -> None:
    bank, food = dollars(book)
    book.client.put("/api/rates/USD/2026-03-01", json={"rate": "0.915"})
    book.post("expense", bank, "2026-03-05", "3.33", food)
    assert book.lines("2026-03") == {"602": "3.05"}  # 3.04695 rounds up
    book.post("refund", bank, "2026-03-06", "3.33", food)
    assert book.lines("2026-03") == {"602": "0.00"}
    [line] = book.month("2026-03")["expenses"]
    assert [r["base_amount"] for r in line["rows"]] == ["3.05", "-3.05"]


def test_a_line_is_the_sum_of_rounded_rows(book: Statement) -> None:
    bank, food = dollars(book)
    book.client.put("/api/rates/USD/2026-03-01", json={"rate": "0.5"})
    for day in ("2026-03-05", "2026-03-06", "2026-03-07"):
        book.post("expense", bank, day, "0.01", food)
    assert book.lines("2026-03") == {"602": "0.03"}  # each 0.005 rounds to 0.01


def test_a_yen_expense(book: Statement) -> None:
    bank, food = dollars(book, "JPY")
    book.client.put("/api/rates/JPY/2026-03-01", json={"rate": "0.0061"})
    book.post("expense", bank, "2026-03-05", "1000", food)
    assert book.lines("2026-03") == {"602": "6.10"}


def test_each_amount_uses_the_rate_of_its_own_date(book: Statement) -> None:
    bank, food = dollars(book)
    book.client.put("/api/rates/USD/2026-03-01", json={"rate": "0.9"})
    book.client.put("/api/rates/USD/2026-03-10", json={"rate": "0.8"})
    book.post("expense", bank, "2026-03-09", "10.00", food)
    book.post("expense", bank, "2026-03-10", "10.00", food)
    [line] = book.month("2026-03")["expenses"]
    assert [r["base_amount"] for r in line["rows"]] == ["9.00", "8.00"]


# 12. No rate on or before the date: left out and named
def test_an_amount_with_no_rate_is_left_out_and_named(book: Statement) -> None:
    bank, food = dollars(book)
    book.client.put("/api/rates/USD/2026-03-10", json={"rate": "0.9"})
    book.post("expense", bank, "2026-03-05", "10.00", food)
    book.post("expense", bank, "2026-03-12", "10.00", food)
    got = book.month("2026-03")
    assert got["missing"] == [{"currency": "USD", "date": "2026-03-05"}]
    assert book.lines("2026-03") == {"602": "9.00"}


# 13. Every line equals the sum of its rows; totals the sum of their lines
def test_lines_add_up_to_their_rows(book: Statement) -> None:
    bank, abroad = book.account(), book.account("Abroad", currency="USD")
    book.client.put("/api/rates/USD/2026-03-01", json={"rate": "0.917"})
    salary, food, rent = (
        book.category("Pay", "705"),
        book.category("Food", "602"),
        book.category("Flat", "621"),
    )
    for i, amount in enumerate(["1.11", "2.22", "3.33", "4.44"]):
        book.post("expense", abroad, f"2026-03-0{i + 1}", amount, food)
        book.post("expense", bank, f"2026-03-1{i}", amount, rent)
    book.post("income", abroad, "2026-03-20", "1999.99", salary)
    got = book.month("2026-03")

    def cents(text: str) -> int:
        return int(text.replace(".", ""))

    for line in got["income"] + got["expenses"]:
        assert cents(line["total"]) == sum(cents(r["base_amount"]) for r in line["rows"])
    assert cents(got["total_expenses"]) == sum(cents(line["total"]) for line in got["expenses"])
    assert cents(got["result"]) == cents(got["total_income"]) - cents(got["total_expenses"])


def test_no_base_currency_is_refused(signed_in: Any) -> None:
    assert signed_in.get("/api/statement", params={"month": "2026-03"}).status_code == 409
