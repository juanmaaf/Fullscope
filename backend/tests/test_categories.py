import importlib.util
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError

from fullscope.accounts.models import Account
from fullscope.categories.models import Category
from fullscope.db import SessionLocal
from fullscope.journal.chart import CATEGORY_PARENTS
from fullscope.journal.models import Entry, Posting

CONFIG = Path(__file__).parents[1] / "pyproject.toml"
NOW = datetime(2026, 3, 1, tzinfo=UTC)
DEFAULT_KEYS = {
    "groceries",
    "rent",
    "home_maintenance",
    "professional_services",
    "transport",
    "insurance",
    "bank_fees",
    "utilities",
    "phone_internet",
    "eating_out",
    "leisure",
    "clothing",
    "health",
    "education",
    "other_expenses",
    "local_taxes",
    "loan_interest",
    "gifts_given",
    "salary",
    "public_benefits",
    "rental_income",
    "dividends",
    "interest",
    "other_income",
}


def _insert_defaults() -> None:
    """The migration's defaults again: the autouse fixture empties every table before a test."""
    path = CONFIG.parent / "migrations" / "versions" / "7b1c4e9a2d60_categories.py"
    spec = importlib.util.spec_from_file_location("categories_migration", path)
    assert spec is not None and spec.loader is not None
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    with SessionLocal() as db:
        for key, parent in migration.DEFAULTS:
            db.add(Category(default_key=key, parent_code=parent, hidden=False, created_at=NOW))
        db.commit()


@pytest.fixture
def client(signed_in: TestClient) -> TestClient:
    _insert_defaults()
    return signed_in


def listed(client: TestClient) -> list[dict[str, Any]]:
    response = client.get("/api/categories")
    assert response.status_code == 200
    return response.json()


def by_key(client: TestClient, key: str) -> dict[str, Any]:
    return next(c for c in listed(client) if c["default_key"] == key)


def add(client: TestClient, name: str, parent_code: str = "629") -> dict[str, Any]:
    response = client.post("/api/categories", json={"name": name, "parent_code": parent_code})
    assert response.status_code == 201, response.text
    return response.json()


def post_to(category_id: int, *amounts: int) -> None:
    """One entry per amount: the category against a bank account."""
    with SessionLocal() as db:
        bank = db.scalar(select(Account.id))
        if bank is None:
            account = Account(
                name="Bank", name_key="bank", type="cash", currency="EUR", created_at=NOW
            )
            db.add(account)
            db.flush()
            bank = account.id
        for amount in amounts:
            entry = Entry(date=date(2026, 3, 1), template="manual", created_at=NOW)
            entry.postings.extend(
                [
                    Posting(category_id=category_id, currency="EUR", amount_minor=amount),
                    Posting(account_id=bank, currency="EUR", amount_minor=-amount),
                ]
            )
            db.add(entry)
        db.commit()


def test_the_defaults_each_sit_under_an_allowed_parent(client: TestClient) -> None:
    categories = listed(client)
    assert {c["default_key"] for c in categories} == DEFAULT_KEYS
    assert all(c["parent_code"] in CATEGORY_PARENTS for c in categories)
    assert all(c["name"] is None and not c["hidden"] for c in categories)
    assert by_key(client, "salary")["parent_code"] == "705"


def test_the_migration_inserts_the_defaults_and_keeps_postings(tmp_path: Path) -> None:
    config = Config(toml_file=CONFIG)
    engine = create_engine(f"sqlite:///{tmp_path / 'before.db'}")
    posting_columns = "id, entry_id, account_id, system_code, currency, amount_minor"
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "5d2e8a41c7f3")
        for statement in [
            "INSERT INTO account VALUES (1, 'Bank', 'bank', 'cash', 'EUR', '2026-01-01')",
            "INSERT INTO entry VALUES (1, '2026-03-01', 'manual', NULL, '2026-03-01')",
            "INSERT INTO posting VALUES (1, 1, 1, NULL, 'EUR', -1234)",
            "INSERT INTO posting VALUES (2, 1, NULL, '629.EF', 'EUR', 1234)",
        ]:
            connection.execute(text(statement))
        connection.commit()
        query = text(f"SELECT {posting_columns} FROM posting ORDER BY id")  # noqa: S608
        before = list(connection.execute(query))

        command.upgrade(config, "head")

        assert list(connection.execute(query)) == before
        keys = connection.execute(text("SELECT default_key FROM category")).scalars()
        assert set(keys) == DEFAULT_KEYS
    engine.dispose()


def test_renaming_a_default_stores_the_typed_name(client: TestClient) -> None:
    groceries = by_key(client, "groceries")
    response = client.patch(f"/api/categories/{groceries['id']}", json={"name": " Food "})
    assert response.status_code == 200
    assert (response.json()["name"], response.json()["default_key"]) == ("Food", "groceries")


@pytest.mark.parametrize("name", ["", "   ", "x" * 101])
def test_a_name_must_be_1_to_100_characters(client: TestClient, name: str) -> None:
    assert (
        client.post("/api/categories", json={"name": name, "parent_code": "629"}).status_code == 422
    )


def test_names_are_unique_ignoring_case(client: TestClient) -> None:
    add(client, "Pets")
    response = client.post("/api/categories", json={"name": "PETS", "parent_code": "602"})
    assert response.status_code == 409


def test_a_parent_outside_the_list_is_rejected(client: TestClient) -> None:
    for parent in ["999", "572", "629.EF"]:
        response = client.post("/api/categories", json={"name": "Pets", "parent_code": parent})
        assert response.status_code == 422


def test_the_parent_changes_only_within_expenses_or_income(client: TestClient) -> None:
    pets = add(client, "Pets", "629")
    assert (
        client.patch(f"/api/categories/{pets['id']}", json={"parent_code": "602"}).json()[
            "parent_code"
        ]
        == "602"
    )
    response = client.patch(f"/api/categories/{pets['id']}", json={"parent_code": "705"})
    assert response.status_code == 422


def test_a_hidden_category_is_still_listed_with_its_postings(client: TestClient) -> None:
    leisure = by_key(client, "leisure")
    post_to(leisure["id"], 1500)
    response = client.patch(f"/api/categories/{leisure['id']}", json={"hidden": True})
    assert response.status_code == 200
    assert {"hidden": True, "posting_count": 1}.items() <= by_key(client, "leisure").items()


def test_merging_moves_every_posting_then_deletes(client: TestClient) -> None:
    source, target = by_key(client, "eating_out"), by_key(client, "groceries")
    post_to(source["id"], 1000, 2050, 30)
    post_to(target["id"], 700)
    with SessionLocal() as db:
        moved = set(db.scalars(select(Posting.id).where(Posting.category_id == source["id"])))

    response = client.post(f"/api/categories/{source['id']}/merge", json={"into": target["id"]})

    assert response.status_code == 204
    assert all(c["id"] != source["id"] for c in listed(client))
    assert by_key(client, "groceries")["posting_count"] == 4
    with SessionLocal() as db:
        rows = db.scalars(select(Posting).where(Posting.id.in_(moved))).all()
        assert {(p.category_id, p.amount_minor) for p in rows} == {
            (target["id"], 1000),
            (target["id"], 2050),
            (target["id"], 30),
        }


def test_merging_into_itself_income_or_a_missing_category_is_refused(
    client: TestClient,
) -> None:
    rent, salary = by_key(client, "rent"), by_key(client, "salary")
    post_to(rent["id"], 80000)
    merge = f"/api/categories/{rent['id']}/merge"
    assert client.post(merge, json={"into": rent["id"]}).status_code == 422
    assert client.post(merge, json={"into": salary["id"]}).status_code == 422
    assert by_key(client, "rent")["posting_count"] == 1
    assert client.post(merge, json={"into": 999999}).status_code == 404
    assert client.post("/api/categories/999999/merge", json={"into": rent["id"]}).status_code == 404


def test_deleting_a_category_with_postings_is_refused(client: TestClient) -> None:
    rent = by_key(client, "rent")
    post_to(rent["id"], 80000)
    assert client.delete(f"/api/categories/{rent['id']}").status_code == 409
    assert by_key(client, "rent")["posting_count"] == 1


def test_deleting_a_category_without_postings(client: TestClient) -> None:
    pets = add(client, "Pets")
    assert client.delete(f"/api/categories/{pets['id']}").status_code == 204
    assert all(c["id"] != pets["id"] for c in listed(client))


def test_a_posting_to_a_category_and_an_account_is_refused() -> None:
    _insert_defaults()
    with SessionLocal() as db:
        account = Account(name="Bank", name_key="bank", type="cash", currency="EUR", created_at=NOW)
        db.add(account)
        db.flush()
        category_id = db.scalar(select(Category.id))
        entry = Entry(date=date(2026, 3, 1), template="manual", created_at=NOW)
        entry.postings.append(
            Posting(category_id=category_id, account_id=account.id, currency="EUR", amount_minor=1)
        )
        db.add(entry)
        with pytest.raises(IntegrityError):
            db.commit()


def test_categories_need_a_session() -> None:
    from fullscope.main import app

    assert TestClient(app).get("/api/categories").status_code == 401
