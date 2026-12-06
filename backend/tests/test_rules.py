"""Category rules and import suggestions through the API (#136). Fake data only."""

from datetime import UTC, datetime
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from fullscope.categories.models import Category
from fullscope.db import SessionLocal
from tests.fake_caixabank import movement, xlsx


@pytest.fixture
def api(signed_in: TestClient) -> TestClient:
    assert signed_in.put("/api/base-currency", json={"code": "EUR"}).status_code == 200
    return signed_in


def account(client: TestClient, name: str = "Bank") -> int:
    form = {"name": name, "type": "cash", "currency": "EUR"}
    return client.post("/api/accounts", json=form).json()["id"]


def category(client: TestClient, name: str, parent_code: str = "629") -> int:
    return client.post("/api/categories", json={"name": name, "parent_code": parent_code}).json()[
        "id"
    ]


def default(key: str, parent_code: str) -> int:
    """A default category; each test starts with none (conftest empties every table)."""
    now = datetime.now(UTC)
    with SessionLocal() as db:
        category = Category(default_key=key, parent_code=parent_code, hidden=False, created_at=now)
        db.add(category)
        db.commit()
        return category.id


def add_rule(client: TestClient, text: str, category_id: int) -> httpx2.Response:
    return client.post("/api/rules", json={"text": text, "category_id": category_id})


def rules(client: TestClient) -> list[dict[str, Any]]:
    return client.get("/api/rules").json()


def upload(client: TestClient, account_id: int, rows: list[list[object]]) -> dict[str, Any]:
    url = f"/api/accounts/{account_id}/imports?source=caixabank"
    batch_id = client.post(url, content=xlsx(rows)).json()["batch"]["id"]
    return client.get(f"/api/imports/{batch_id}").json()


def by_label(batch: dict[str, Any], label: str) -> dict[str, Any]:
    return next(r for r in batch["rows"] if r["label"] == label)


# 7. Rules API
def test_rules_are_added_last_edited_and_deleted(api: TestClient) -> None:
    food, fun = category(api, "Food"), category(api, "Fun")
    first = add_rule(api, " MERCADONA ", food).json()
    assert first == {"id": first["id"], "text": "MERCADONA", "category_id": food}
    second = add_rule(api, "CINE", fun).json()
    assert [r["id"] for r in rules(api)] == [first["id"], second["id"]]
    changed = api.put(f"/api/rules/{first['id']}", json={"text": "LIDL", "category_id": fun})
    assert changed.json()["text"] == "LIDL"
    assert api.delete(f"/api/rules/{second['id']}").status_code == 204
    assert [r["text"] for r in rules(api)] == ["LIDL"]
    assert api.delete(f"/api/rules/{second['id']}").status_code == 404


def test_a_rule_can_go_just_before_another(api: TestClient) -> None:
    food = category(api, "Food")
    a, b = (add_rule(api, text, food).json()["id"] for text in ("A", "B"))
    form = {"text": "B FIRST", "category_id": food, "before_id": b}
    assert api.post("/api/rules", json=form).status_code == 201
    assert [r["text"] for r in rules(api)] == ["A", "B FIRST", "B"]
    api.delete(f"/api/rules/{a}")
    gone = {"text": "LAST", "category_id": food, "before_id": a}
    assert api.post("/api/rules", json=gone).status_code == 201
    assert [r["text"] for r in rules(api)] == ["B FIRST", "B", "LAST"]


def test_empty_text_or_a_missing_or_hidden_category_is_refused(api: TestClient) -> None:
    food = category(api, "Food")
    assert add_rule(api, "  ", food).status_code == 422
    assert add_rule(api, "X" * 101, food).status_code == 422
    assert add_rule(api, "SHOP", 999).status_code == 422
    assert api.patch(f"/api/categories/{food}", json={"hidden": True}).status_code == 200
    assert add_rule(api, "SHOP", food).status_code == 422
    assert rules(api) == []


def test_a_rule_keeps_a_category_hidden_after_it_was_made(api: TestClient) -> None:
    food, fun = category(api, "Food"), category(api, "Fun")
    rule_id = add_rule(api, "SHOP", food).json()["id"]
    api.patch(f"/api/categories/{food}", json={"hidden": True})
    kept = api.put(f"/api/rules/{rule_id}", json={"text": "STORE", "category_id": food})
    assert (kept.status_code, kept.json()["text"]) == (200, "STORE")
    api.put(f"/api/rules/{rule_id}", json={"text": "STORE", "category_id": fun})
    back = api.put(f"/api/rules/{rule_id}", json={"text": "STORE", "category_id": food})
    assert back.status_code == 422


def test_reordering_needs_every_rule_once(api: TestClient) -> None:
    food = category(api, "Food")
    a, b, c = (add_rule(api, text, food).json()["id"] for text in ("A", "B", "C"))
    assert api.put("/api/rules/order", json={"rule_ids": [c, a]}).status_code == 422
    assert api.put("/api/rules/order", json={"rule_ids": [c, a, a]}).status_code == 422
    response = api.put("/api/rules/order", json={"rule_ids": [c, a, b]})
    assert [r["text"] for r in response.json()] == ["C", "A", "B"]
    assert [r["text"] for r in rules(api)] == ["C", "A", "B"]


# 8. Merging moves rules; deleting a category deletes them
def test_merging_a_category_moves_its_rules(api: TestClient) -> None:
    food, groceries = category(api, "Food"), category(api, "Groceries2")
    add_rule(api, "SHOP", food)
    assert api.post(f"/api/categories/{food}/merge", json={"into": groceries}).status_code == 204
    assert [r["category_id"] for r in rules(api)] == [groceries]


def test_deleting_a_category_deletes_its_rules(api: TestClient) -> None:
    food = category(api, "Food")
    add_rule(api, "SHOP", food)
    assert api.delete(f"/api/categories/{food}").status_code == 204
    assert rules(api) == []


# 1-6. Suggestions on an import's rows
def test_rows_come_with_suggestions_and_their_source(api: TestClient) -> None:
    bank, food, fees = account(api), category(api, "Food"), default("bank_fees", "626")
    rule_id = add_rule(api, "mercadona", food).json()["id"]
    batch = upload(
        api,
        bank,
        [
            movement("03/03/2026", expense=3, balance=93, label="BIZUM A AMIGO"),
            movement("02/03/2026", expense=2, balance=96, label="COMISION MANTENIMIENTO"),
            movement("01/03/2026", expense=2, balance=98, label="COMPRA MERCADONA"),
        ],
    )
    assert by_label(batch, "COMPRA MERCADONA")["suggestion"] == {
        "template": "expense",
        "category_id": food,
        "to_account_id": None,
        "source": "rule",
        "rule_id": rule_id,
        "rule_text": "mercadona",
        "pair": None,
    }
    built_in = by_label(batch, "COMISION MANTENIMIENTO")["suggestion"]
    assert (built_in["source"], built_in["category_id"]) == ("built_in", fees)
    bizum = by_label(batch, "BIZUM A AMIGO")
    assert (bizum["suggestion"], bizum["bizum"]) == (None, True)


def test_same_as_last_time_follows_confirmed_rows_of_the_same_account(api: TestClient) -> None:
    bank, other = account(api), account(api, "Other")
    food = category(api, "Food")
    first = upload(api, bank, [movement("01/03/2026", expense=2, balance=98, label="SHOP  FAKE")])
    confirm = {"row_id": first["rows"][0]["id"], "template": "expense", "category_id": food}
    url = f"/api/imports/{first['id']}/confirm"
    assert api.post(url, json={"rows": [confirm]}).status_code == 200

    later = upload(api, bank, [movement("05/03/2026", expense=4, balance=94, label="SHOP FAKE")])
    suggestion = later["rows"][0]["suggestion"]
    assert (suggestion["source"], suggestion["category_id"]) == ("last_time", food)

    elsewhere = upload(
        api, other, [movement("05/03/2026", expense=4, balance=94, label="SHOP FAKE")]
    )
    assert elsewhere["rows"][0]["suggestion"] is None

    entry_id = api.get(f"/api/imports/{first['id']}").json()["rows"][0]["entry_id"]
    assert api.delete(f"/api/entries/{entry_id}").status_code == 204
    assert api.get(f"/api/imports/{later['id']}").json()["rows"][0]["suggestion"] is None


def test_last_time_keeps_the_transfer_account(api: TestClient) -> None:
    bank, savings = account(api), account(api, "Savings")
    first = upload(api, bank, [movement("01/03/2026", expense=50, balance=50, label="TO SAVINGS")])
    confirm = {"row_id": first["rows"][0]["id"], "template": "transfer", "to_account_id": savings}
    api.post(f"/api/imports/{first['id']}/confirm", json={"rows": [confirm]})
    later = upload(api, bank, [movement("01/04/2026", expense=50, balance=0, label="TO SAVINGS")])
    suggestion = later["rows"][0]["suggestion"]
    assert (suggestion["template"], suggestion["to_account_id"]) == ("transfer", savings)


def test_confirmed_and_skipped_rows_have_no_suggestion(api: TestClient) -> None:
    bank, food = account(api), category(api, "Food")
    add_rule(api, "SHOP", food)
    batch = upload(
        api,
        bank,
        [
            movement("02/03/2026", expense=2, balance=96, label="SHOP B"),
            movement("01/03/2026", expense=2, balance=98, label="SHOP A"),
        ],
    )
    skipped = by_label(batch, "SHOP B")["id"]
    api.post(f"/api/imports/{batch['id']}/skip", json={"row_ids": [skipped]})
    after = api.get(f"/api/imports/{batch['id']}").json()
    assert by_label(after, "SHOP B")["suggestion"] is None
    assert by_label(after, "SHOP A")["suggestion"] is not None


def test_rules_need_a_session() -> None:
    from fullscope.main import app

    assert TestClient(app).get("/api/rules").status_code == 401
