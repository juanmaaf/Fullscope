"""Export version 2: categories and entries (#121). Version 1 files still import."""

import copy
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from fullscope.accounts.models import Account
from fullscope.balances.models import Balance
from fullscope.budgets.models import BudgetLimit
from fullscope.categories.models import Category
from fullscope.closing.models import MonthClose
from fullscope.db import SessionLocal
from fullscope.imports.models import ImportBatch
from fullscope.journal.models import Entry
from fullscope.rates.models import BaseCurrency, ExchangeRate
from fullscope.rules.models import CategoryRule

# A few of the migration's defaults: enough to stand for a fresh install.
DEFAULTS = [("groceries", "602"), ("rent", "621"), ("utilities", "628"), ("salary", "705")]
# Version 3 adds these (#155).
V3 = ("imports", "rules", "closed_through", "budget_limits")
DATES = ["2026-02-28", "2026-03-01", "2026-03-05", "2026-03-06", "2026-03-07", "2026-03-08"]


def fresh_install() -> None:
    """No financial data, and the default categories untouched; keeps the signed-in user."""
    with SessionLocal() as db:
        for model in (
            *(BudgetLimit, CategoryRule, ImportBatch, MonthClose, Entry, Balance, Account),
            *(ExchangeRate, BaseCurrency, Category),
        ):
            db.execute(delete(model))
        now = datetime.now(UTC)
        for key, parent in DEFAULTS:
            db.add(Category(default_key=key, parent_code=parent, hidden=False, created_at=now))
        db.commit()


def ids(client: TestClient) -> dict[str, int]:
    """Category ids by default key or typed name."""
    return {c["name"] or c["default_key"]: c["id"] for c in client.get("/api/categories").json()}


def fill(client: TestClient) -> None:
    """Every template, a cross-currency transfer, a hidden and a renamed category."""
    fresh_install()
    client.put("/api/base-currency", json={"code": "EUR"})
    client.put("/api/rates/USD/2026-03-01", json={"rate": "0.92"})
    accounts: dict[str, int] = {}
    for name, account_type, currency in [
        ("Bank", "cash", "EUR"),
        ("Card", "credit_card", "EUR"),
        ("Dollars", "cash", "USD"),
    ]:
        form = {"name": name, "type": account_type, "currency": currency}
        accounts[name] = client.post("/api/accounts", json=form).json()["id"]
    client.put(f"/api/accounts/{accounts['Bank']}/balances/2026-02-28", json={"amount": "1000"})
    category = ids(client)
    client.patch(f"/api/categories/{category['groceries']}", json={"name": "Food"})
    client.delete(f"/api/categories/{category['rent']}")
    pets = client.post("/api/categories", json={"name": "Pets", "parent_code": "629"}).json()["id"]
    bank, card, dollars = accounts["Bank"], accounts["Card"], accounts["Dollars"]
    for on, form in [
        (
            "2026-03-01",
            {"template": "income", "account_id": bank, "category_id": category["salary"]},
        ),
        (
            "2026-03-05",
            {"template": "expense", "account_id": card, "category_id": category["groceries"]},
        ),
        ("2026-03-05", {"template": "expense", "account_id": bank, "category_id": pets}),
        (
            "2026-03-05",
            {"template": "expense", "account_id": bank, "category_id": category["utilities"]},
        ),
        (
            "2026-03-06",
            {"template": "refund", "account_id": bank, "category_id": category["groceries"]},
        ),
        ("2026-03-07", {"template": "transfer", "account_id": bank, "to_account_id": card}),
        (
            "2026-03-08",
            {
                "template": "transfer",
                "account_id": bank,
                "to_account_id": dollars,
                "to_amount": "110.00",
            },
        ),
    ]:
        response = client.post(
            "/api/entries", json={**form, "date": on, "amount": "45.50", "note": "n"}
        )
        assert response.status_code == 201, response.json()
    client.patch(f"/api/categories/{category['utilities']}", json={"hidden": True})


def export(client: TestClient) -> dict[str, Any]:
    data = client.get("/api/export").json()
    del data["exported_at"]
    return data


def net_worths(client: TestClient) -> list[str]:
    return [client.get("/api/net-worth", params={"on": d}).json()["net_worth"] for d in DATES]


def without_version_5(data: dict[str, Any]) -> dict[str, Any]:
    """The file without the fields version 5 adds (#203): as an older Fullscope wrote it."""
    data = copy.deepcopy(data)
    for account in data["accounts"]:
        del account["isin"], account["units"]
    entries: list[dict[str, Any]] = data.get("entries") or []
    for entry in entries:
        for posting in entry["postings"]:
            del posting["fund"]
    return data


def restore(client: TestClient, data: dict[str, Any]) -> Any:
    fresh_install()
    return client.post("/api/import", json={**data, "exported_at": "2026-03-09T00:00:00Z"})


def test_export_then_import_restores_entries_categories_and_net_worth(
    signed_in: TestClient,
) -> None:
    fill(signed_in)
    before, worth = export(signed_in), net_worths(signed_in)
    assert before["version"] == 5
    assert restore(signed_in, before).status_code == 204
    assert export(signed_in) == before
    assert net_worths(signed_in) == worth


def test_categories_come_back_as_they_were(signed_in: TestClient) -> None:
    fill(signed_in)
    assert restore(signed_in, export(signed_in)).status_code == 204
    categories = {
        (c["default_key"], c["name"], c["parent_code"], c["hidden"])
        for c in signed_in.get("/api/categories").json()
    }
    assert categories == {
        ("groceries", "Food", "602", False),
        ("utilities", None, "628", True),
        ("salary", None, "705", False),
        (None, "Pets", "629", False),
    }


def test_entries_on_the_same_date_keep_their_order(signed_in: TestClient) -> None:
    fill(signed_in)
    restore(signed_in, export(signed_in))
    same_day = [e for e in export(signed_in)["entries"] if e["date"] == "2026-03-05"]
    categories = [e["postings"][0]["category"] for e in same_day]
    assert [c["default_key"] or c["name"] for c in categories] == ["groceries", "Pets", "utilities"]


def test_changes_made_to_the_install_before_import_dont_block_it(signed_in: TestClient) -> None:
    fill(signed_in)
    before = export(signed_in)
    fresh_install()
    category = ids(signed_in)
    # The file calls groceries "Food"; here salary took that name, and groceries is gone.
    signed_in.patch(f"/api/categories/{category['salary']}", json={"name": "Food"})
    signed_in.delete(f"/api/categories/{category['groceries']}")
    response = signed_in.post("/api/import", json={**before, "exported_at": "2026-03-09T00:00:00Z"})
    assert response.status_code == 204, response.json()
    after = export(signed_in)
    # groceries comes back as a new row, so it moves to the end of the list.
    assert unordered(after.pop("categories")) == unordered(before.pop("categories"))
    assert after == before


def unordered(categories: list[dict[str, Any]]) -> set[tuple[Any, ...]]:
    return {tuple(c.values()) for c in categories}


def test_a_version_1_file_still_imports_and_keeps_the_defaults(signed_in: TestClient) -> None:
    fresh_install()
    signed_in.put("/api/base-currency", json={"code": "EUR"})
    form = {"name": "Bank", "type": "cash", "currency": "EUR"}
    bank = signed_in.post("/api/accounts", json=form).json()["id"]
    signed_in.put(f"/api/accounts/{bank}/balances/2026-02-28", json={"amount": "1000"})
    before = export(signed_in)
    version_1 = {k: v for k, v in before.items() if k not in ("categories", "entries", *V3)}
    version_1 = without_version_5(version_1)
    assert restore(signed_in, {**version_1, "version": 1}).status_code == 204
    assert export(signed_in) == before
    assert len(signed_in.get("/api/categories").json()) == len(DEFAULTS)


def broken(data: dict[str, Any], change: str) -> dict[str, Any]:
    data = copy.deepcopy(data)
    expense = next(e for e in data["entries"] if e["template"] == "expense")
    debit, credit = expense["postings"]  # category +, account -
    match change:
        case "unbalanced":
            debit["amount"] = "45.51"
        case "unknown account":
            credit["account"] = "Nowhere"
        case "unknown category":
            debit["category"] = {"name": "Nothing"}
        case "unknown system code":
            debit.pop("category")
            debit["system_code"] = "999"
        case "two targets":
            debit["account"] = "Bank"
        case "no target":
            debit.pop("category")
        case "extra decimals":
            debit["amount"], credit["amount"] = "45.501", "-45.501"
        case "not its template":
            debit.pop("category")
            debit["account"] = "Card" if credit["account"] == "Bank" else "Bank"
        case "income category":
            debit["category"] = {"default_key": "salary"}
        case "no entries in version 2":
            del data["entries"]
        case "entries in version 1":
            data["version"] = 1
        case "second default":
            data["categories"].append(
                {"default_key": "salary", "name": None, "parent_code": "705", "hidden": False}
            )
        case _:
            raise AssertionError(change)
    return data


@pytest.mark.parametrize(
    "change",
    [
        "unbalanced",
        "unknown account",
        "unknown category",
        "unknown system code",
        "two targets",
        "no target",
        "extra decimals",
        "not its template",
        "income category",
        "no entries in version 2",
        "entries in version 1",
        "second default",
    ],
)
def test_a_bad_entry_is_named_and_nothing_is_written(signed_in: TestClient, change: str) -> None:
    fill(signed_in)
    data = broken(export(signed_in), change)
    response = restore(signed_in, data)
    assert response.status_code == 422, change
    assert response.json()["detail"].startswith(("entries.", "categories.", "version")), (
        response.json()
    )
    after = export(signed_in)
    assert (after["accounts"], after["entries"], after["base_currency"]) == ([], [], None)
    assert {c["default_key"] for c in after["categories"]} == {key for key, _ in DEFAULTS}
