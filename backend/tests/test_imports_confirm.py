"""Review and confirm an import (#135): entries, skipped rows, closing balance, undo.

EUR base; a fake March file for an account with 1000.00 on 28 February.
"""

from pathlib import Path
from typing import Any

import httpx2
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from tests.fake_caixabank import movement, xlsx

# Newest first, as the bank exports it.
MARCH = [
    movement("04/03/2026", expense=50, balance=1042.5, label="TRANSFER TO SAVINGS"),
    movement("03/03/2026", income=5, balance=1092.5, label="REFUND SHOP"),
    movement("02/03/2026", expense=12.5, balance=1087.5, label="SHOP", extra=("CARD", "FAKE")),
    movement("01/03/2026", income=100, balance=1100, label="SALARY"),
]


@pytest.fixture
def api(signed_in: TestClient) -> TestClient:
    assert signed_in.put("/api/base-currency", json={"code": "EUR"}).status_code == 200
    return signed_in


def account(client: TestClient, name: str, currency: str = "EUR") -> int:
    form = {"name": name, "type": "cash", "currency": currency}
    return client.post("/api/accounts", json=form).json()["id"]


def category(client: TestClient, name: str, parent_code: str) -> int:
    return client.post("/api/categories", json={"name": name, "parent_code": parent_code}).json()[
        "id"
    ]


def put_balance(client: TestClient, account_id: int, on: str, amount: str) -> None:
    path = f"/api/accounts/{account_id}/balances/{on}"
    assert client.put(path, json={"amount": amount}).status_code == 200


def balances(client: TestClient, account_id: int) -> list[dict[str, str]]:
    return client.get(f"/api/accounts/{account_id}/balances").json()


def net_worth(client: TestClient, on: str) -> str:
    return client.get("/api/net-worth", params={"on": on}).json()["net_worth"]


def entries(client: TestClient) -> list[dict[str, Any]]:
    return client.get("/api/entries").json()["entries"]


class Setup:
    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.bank = account(client, "Bank")
        put_balance(client, self.bank, "2026-02-28", "1000.00")
        self.food = category(client, "Food", "629")
        self.salary = category(client, "Salary", "705")
        url = f"/api/accounts/{self.bank}/imports?source=caixabank"
        body = client.post(url, content=xlsx(MARCH)).json()
        self.batch = body["batch"]["id"]
        rows = self.detail()["rows"]
        self.salary_row, self.shop_row, self.refund_row, self.transfer_row = (r["id"] for r in rows)

    def detail(self) -> dict[str, Any]:
        return self.client.get(f"/api/imports/{self.batch}").json()

    def row(self, row_id: int) -> dict[str, Any]:
        return next(r for r in self.detail()["rows"] if r["id"] == row_id)

    def confirm(self, *choices: dict[str, Any]) -> httpx2.Response:
        return self.client.post(f"/api/imports/{self.batch}/confirm", json={"rows": choices})

    def skip(self, *row_ids: int, back: bool = False) -> httpx2.Response:
        path = f"/api/imports/{self.batch}/{'unskip' if back else 'skip'}"
        return self.client.post(path, json={"row_ids": row_ids})

    def closing(self, replace: bool = False) -> httpx2.Response:
        path = f"/api/imports/{self.batch}/closing-balance"
        return self.client.put(path, json={"replace": replace})

    def entry(self, row_id: int) -> dict[str, Any]:
        return self.client.get(f"/api/entries/{self.row(row_id)['entry_id']}").json()


@pytest.fixture
def s(api: TestClient) -> Setup:
    return Setup(api)


def expense(row_id: int, category_id: int) -> dict[str, Any]:
    return {"row_id": row_id, "template": "expense", "category_id": category_id}


# 1. An expense, exactly, on the operation date
def test_a_negative_row_confirmed_as_an_expense(s: Setup) -> None:
    assert s.confirm(expense(s.shop_row, s.food)).status_code == 200
    entry = s.entry(s.shop_row)
    assert (entry["template"], entry["date"], entry["amount"]) == ("expense", "2026-03-02", "12.50")
    assert (entry["account_id"], entry["category_id"]) == (s.bank, s.food)
    assert net_worth(s.client, "2026-03-01") == "1000.00"
    assert net_worth(s.client, "2026-03-02") == "987.50"


# 2. Income and refund
def test_positive_rows_confirmed_as_income_and_refund(s: Setup) -> None:
    response = s.confirm(
        {"row_id": s.salary_row, "template": "income", "category_id": s.salary},
        {"row_id": s.refund_row, "template": "refund", "category_id": s.food},
    )
    assert response.status_code == 200
    assert s.entry(s.salary_row)["amount"] == "100.00"
    assert s.entry(s.refund_row)["amount"] == "5.00"
    assert net_worth(s.client, "2026-03-03") == "1105.00"


# 3. Wrong sign: nothing in the request is saved
def test_a_wrong_sign_refuses_the_whole_request(s: Setup) -> None:
    response = s.confirm(
        expense(s.shop_row, s.food),
        {"row_id": s.transfer_row, "template": "income", "category_id": s.salary},
    )
    assert response.status_code == 422
    assert response.json()["detail"].startswith(f"Row {s.transfer_row}: ")
    assert entries(s.client) == []
    assert all(r["entry_id"] is None for r in s.detail()["rows"])


def test_a_category_of_the_wrong_kind_is_refused(s: Setup) -> None:
    assert s.confirm(expense(s.shop_row, s.salary)).status_code == 422
    assert entries(s.client) == []


# 4. Transfers
def test_transfers_out_and_in_follow_the_row_sign(s: Setup) -> None:
    savings = account(s.client, "Savings")
    response = s.confirm(
        {"row_id": s.transfer_row, "template": "transfer", "to_account_id": savings},
        {"row_id": s.salary_row, "template": "transfer", "to_account_id": savings},
    )
    assert response.status_code == 200
    out = s.entry(s.transfer_row)
    assert (out["account_id"], out["to_account_id"], out["amount"]) == (s.bank, savings, "50.00")
    incoming = s.entry(s.salary_row)
    assert (incoming["account_id"], incoming["to_account_id"]) == (savings, s.bank)
    assert incoming["amount"] == "100.00"


def test_a_transfer_with_an_account_in_another_currency_is_refused(s: Setup) -> None:
    dollars = account(s.client, "Dollars", "USD")
    choice = {"row_id": s.transfer_row, "template": "transfer", "to_account_id": dollars}
    assert s.confirm(choice).status_code == 422
    unknown = {"row_id": s.transfer_row, "template": "transfer", "to_account_id": 999}
    assert s.confirm(unknown).status_code == 422


# 5. Each row once
def test_confirming_twice_or_a_skipped_row_is_refused(s: Setup) -> None:
    assert s.confirm(expense(s.shop_row, s.food)).status_code == 200
    assert s.confirm(expense(s.shop_row, s.food)).status_code == 422
    assert s.skip(s.shop_row).status_code == 422  # confirmed rows can't be skipped
    assert s.skip(s.transfer_row).status_code == 200
    assert s.row(s.transfer_row)["skipped"] is True
    assert s.confirm(expense(s.transfer_row, s.food)).status_code == 422
    assert s.skip(s.transfer_row, back=True).status_code == 200
    assert s.confirm(expense(s.transfer_row, s.food)).status_code == 200
    assert len(entries(s.client)) == 2
    assert (s.detail()["row_count"], s.detail()["to_review"]) == (4, 2)


def test_rows_listed_twice_or_from_another_import_are_refused(s: Setup) -> None:
    assert s.confirm(expense(s.shop_row, s.food), expense(s.shop_row, s.food)).status_code == 422
    assert s.confirm(expense(999, s.food)).status_code == 422
    assert s.client.post("/api/imports/999/confirm", json={"rows": []}).status_code == 404


# 6. Deleting the entry returns the row to staged
def test_deleting_the_entry_returns_the_row_to_staged(s: Setup) -> None:
    s.confirm(expense(s.shop_row, s.food))
    entry_id = s.row(s.shop_row)["entry_id"]
    assert s.client.delete(f"/api/entries/{entry_id}").status_code == 204
    assert s.row(s.shop_row)["entry_id"] is None
    assert s.confirm(expense(s.shop_row, s.food)).status_code == 200


# 7. Closing balance
def test_the_closing_balance_is_recorded_exactly(s: Setup) -> None:
    assert s.detail()["closing_balance"] == "1042.50"
    response = s.closing()
    assert response.json() == {"date": "2026-03-04", "amount": "1042.50"}
    assert s.detail()["balance_recorded"] is True
    assert s.closing().status_code == 200  # again: nothing changes
    assert [b["date"] for b in balances(s.client, s.bank)] == ["2026-03-04", "2026-02-28"]


def test_a_different_balance_already_there_is_shown_then_replaced(s: Setup) -> None:
    put_balance(s.client, s.bank, "2026-03-04", "1040.00")
    response = s.closing()
    assert response.status_code == 409
    assert response.json()["detail"] | {"message": None} == {
        "message": None,
        "yours": "1040.00",
        "file": "1042.50",
    }
    assert balances(s.client, s.bank)[0]["amount"] == "1040.00"
    assert s.closing(replace=True).json()["amount"] == "1042.50"
    assert s.detail()["balance_recorded"] is False  # the record was yours


def test_the_closing_balance_ignores_the_bank_order_of_the_last_day(api: TestClient) -> None:
    bank = account(api, "Bank")
    # Opening 1000; really -50 -> 950, then -20 -> 930; the bank lists 950 last.
    rows = [
        movement("01/03/2026", expense=20, balance=930),
        movement("01/03/2026", expense=50, balance=950),
    ]
    url = f"/api/accounts/{bank}/imports?source=caixabank"
    batch = api.post(url, content=xlsx(rows)).json()["batch"]
    assert (batch["balance_misses"], batch["closing_balance"]) == ([], "930.00")


def test_replacing_another_imports_balance_takes_it_over(api: TestClient) -> None:
    bank = account(api, "Bank")
    url = f"/api/accounts/{bank}/imports?source=caixabank"
    first = api.post(url, content=xlsx([movement("01/03/2026", expense=50, balance=950)]))
    second = api.post(url, content=xlsx([movement("01/03/2026", expense=20, balance=930)]))
    first_id, second_id = first.json()["batch"]["id"], second.json()["batch"]["id"]
    assert api.put(f"/api/imports/{first_id}/closing-balance", json={}).status_code == 200
    replaced = api.put(f"/api/imports/{second_id}/closing-balance", json={"replace": True})
    assert replaced.json()["amount"] == "930.00"
    assert api.get(f"/api/imports/{second_id}").json()["balance_recorded"] is True
    assert api.get(f"/api/imports/{first_id}").json()["balance_recorded"] is False

    assert api.delete(f"/api/imports/{first_id}").status_code == 204
    assert balances(api, bank) == [{"date": "2026-03-01", "amount": "930.00"}]
    assert api.delete(f"/api/imports/{second_id}").status_code == 204
    assert balances(api, bank) == []


def test_an_unclear_closing_balance_is_not_recorded(api: TestClient) -> None:
    bank = account(api, "Bank")
    # One day netting to zero: 10000 and 10500 could both be its closing.
    rows = [
        movement("01/03/2026", income=500, balance=10500),
        movement("01/03/2026", expense=500, balance=10000),
    ]
    url = f"/api/accounts/{bank}/imports?source=caixabank"
    batch = api.post(url, content=xlsx(rows)).json()["batch"]
    assert batch["closing_balance"] is None
    response = api.put(f"/api/imports/{batch['id']}/closing-balance", json={})
    assert response.status_code == 422
    assert balances(api, bank) == []


# 8. Undo
def test_undo_removes_entries_its_balance_and_the_batch(s: Setup) -> None:
    s.confirm(expense(s.shop_row, s.food), expense(s.transfer_row, s.food))
    s.closing()
    assert net_worth(s.client, "2026-03-31") == "1042.50"
    assert s.client.delete(f"/api/imports/{s.batch}").status_code == 204
    assert entries(s.client) == []
    assert [b["date"] for b in balances(s.client, s.bank)] == ["2026-02-28"]
    assert s.client.get("/api/imports").json() == []
    assert net_worth(s.client, "2026-03-31") == "1000.00"


def test_undo_keeps_a_balance_the_user_had_entered(s: Setup) -> None:
    put_balance(s.client, s.bank, "2026-03-04", "1040.00")
    s.closing(replace=True)
    assert s.client.delete(f"/api/imports/{s.batch}").status_code == 204
    assert [b["date"] for b in balances(s.client, s.bank)] == ["2026-03-04", "2026-02-28"]


def test_undoing_an_unknown_import_is_404(api: TestClient) -> None:
    assert api.delete("/api/imports/999").status_code == 404


# 9. After an undo, the same file stages again
def test_the_same_file_stages_again_after_an_undo(s: Setup) -> None:
    s.client.delete(f"/api/imports/{s.batch}")
    url = f"/api/accounts/{s.bank}/imports?source=caixabank"
    assert s.client.post(url, content=xlsx(MARCH)).json()["new"] == 4


# 10. The entry keeps the bank's text
def test_an_imported_entry_shows_the_bank_text(s: Setup) -> None:
    s.confirm(expense(s.shop_row, s.food))
    assert s.entry(s.shop_row)["bank_texts"] == [{"label": "SHOP", "extra": "CARD · FAKE"}]


# The migration keeps batches staged before #135
def test_upgrading_keeps_earlier_batches_and_their_rows(tmp_path: Path) -> None:
    config = Config(toml_file=Path(__file__).parents[1] / "pyproject.toml")
    engine = create_engine(f"sqlite:///{tmp_path / 'before-135.db'}")
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "3e8f1a6c2b47")
        connection.execute(
            text("INSERT INTO account VALUES (1, 'Bank', 'bank', 'cash', 'EUR', '2026-01-01');")
        )
        connection.execute(
            text(
                "INSERT INTO import_batch VALUES"
                " (1, 1, 'caixabank', '2026-03-01', '2026-03-02', '[]', '2026-03-03')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO import_row VALUES (1, 1, 0, '2026-03-01', '2026-03-01', 'SHOP', '',"
                " -1250, 98750, 'fake-hash', NULL)"
            )
        )
        connection.commit()

        command.upgrade(config, "head")

        batch = connection.execute(text("SELECT * FROM import_batch")).mappings().one()
        assert (batch["source"], batch["closing_balance_minor"], batch["balance_id"]) == (
            "caixabank",
            None,
            None,
        )
        assert batch["balance_offers"] == "[]"  # #180
        row = connection.execute(text("SELECT * FROM import_row")).mappings().one()
        assert (row["amount_minor"], row["hash"], row["entry_id"], row["skipped"]) == (
            -1250,
            "fake-hash",
            None,
            0,
        )
    engine.dispose()
