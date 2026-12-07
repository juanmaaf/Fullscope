"""Budgets API (#181, ADR-0023): setting limits, a month's bars, refusals, merging. Fake data."""

from typing import Any

import httpx2
import pytest

from tests.test_statement import Statement


class Budgets(Statement):
    def limit(self, month: str, amount: str | None, **target: Any) -> httpx2.Response:
        return self.client.put(
            "/api/budgets/limits", json={"month": month, "amount": amount, **target}
        )

    def bars(self, month: str, today: str = "2027-01-01") -> list[dict[str, Any]]:
        response = self.client.get("/api/budgets", params={"month": month, "today": today})
        assert response.status_code == 200, response.text
        return response.json()["bars"]


@pytest.fixture
def book(signed_in: Any) -> Budgets:
    return Budgets(signed_in)


def test_a_limit_shows_spent_over_and_the_rows_behind_it(book: Budgets) -> None:
    bank, food = book.account(), book.category("Food", "602")
    book.post("expense", bank, "2026-03-05", "120.00", food)
    assert book.limit("2026-03", "100.00", category_id=food).json() == {
        "category_id": food,
        "line": None,
        "month": "2026-03",
        "amount": "100.00",
    }
    [bar] = book.bars("2026-03")
    assert {k: bar[k] for k in ("limit", "spent", "over", "left", "pace")} == {
        "limit": "100.00",
        "spent": "120.00",
        "over": "20.00",
        "left": "0.00",
        "pace": None,
    }
    assert [(r["date"], r["base_amount"]) for r in bar["rows"]] == [("2026-03-05", "120.00")]


def test_a_limit_changes_and_is_removed_from_a_month_on(book: Budgets) -> None:
    assert book.limit("2026-03", "100.00", line="602").status_code == 200
    assert book.limit("2026-06", "150.00", line="602").status_code == 200
    assert book.limit("2026-08", None, line="602").status_code == 200
    assert book.limit("2026-06", "160.00", line="602").status_code == 200  # changes June's
    limits = book.client.get("/api/budgets/limits").json()
    assert [(x["month"], x["amount"]) for x in limits] == [
        ("2026-03", "100.00"),
        ("2026-06", "160.00"),
        ("2026-08", None),
    ]
    assert book.bars("2026-02") == []
    assert [b["limit"] for b in book.bars("2026-07")] == ["160.00"]
    assert book.bars("2026-08") == []


def test_the_current_month_has_a_pace(book: Budgets) -> None:
    book.limit("2026-03", "100.00", line="629.EF")
    assert book.bars("2026-03", today="2026-03-10")[0]["pace"] == "32.26"


@pytest.mark.parametrize(
    ("target", "amount"),
    [
        ({"line": "681"}, "10.00"),  # vehicle depreciation
        ({"line": "6300"}, "10.00"),  # income tax withheld
        ({"line": "705"}, "10.00"),  # an income line
        ({"line": "602", "category_id": 1}, "10.00"),  # both
        ({}, "10.00"),  # neither
        ({"line": "602"}, "0.00"),
        ({"line": "602"}, "-5.00"),
        ({"line": "602"}, "10.001"),
        ({"category_id": 999}, "10.00"),
    ],
)
def test_a_wrong_limit_is_refused(book: Budgets, target: dict[str, Any], amount: str) -> None:
    assert book.limit("2026-03", amount, **target).status_code == 422
    assert book.client.get("/api/budgets/limits").json() == []


def test_an_income_category_is_refused(book: Budgets) -> None:
    salary = book.category("Pay", "705")
    assert book.limit("2026-03", "10.00", category_id=salary).status_code == 422


def test_without_a_base_currency_limits_and_bars_are_409(signed_in: Any) -> None:
    put = signed_in.put(
        "/api/budgets/limits", json={"month": "2026-03", "amount": "1", "line": "602"}
    )
    assert put.status_code == 409
    assert signed_in.get("/api/budgets", params={"month": "2026-03"}).status_code == 409


# 12. Merging deletes a category's limits; hiding keeps them
def test_merging_deletes_the_categorys_limits_and_hiding_keeps_them(book: Budgets) -> None:
    food, bar, other = (book.category(n, "602") for n in ("Food", "Bar", "Other"))
    book.limit("2026-03", "100.00", category_id=food)
    book.limit("2026-03", "50.00", category_id=bar)
    assert book.client.patch(f"/api/categories/{bar}", json={"hidden": True}).status_code == 200
    merged = book.client.post(f"/api/categories/{food}/merge", json={"into": other})
    assert merged.status_code == 204
    assert [x["category_id"] for x in book.client.get("/api/budgets/limits").json()] == [bar]


def test_an_amount_without_a_rate_is_named_as_missing(book: Budgets) -> None:
    dollars = book.client.post(
        "/api/accounts", json={"name": "Dollars", "type": "cash", "currency": "USD"}
    ).json()["id"]
    food = book.category("Food", "602")
    book.post("expense", dollars, "2026-03-05", "50.00", food)
    book.limit("2026-03", "10.00", category_id=food)
    got = book.client.get("/api/budgets", params={"month": "2026-03"}).json()
    assert (got["bars"][0]["spent"], got["missing"]) == (
        "0.00",
        [{"currency": "USD", "date": "2026-03-05"}],
    )
