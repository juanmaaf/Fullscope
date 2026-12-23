import copy
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from fullscope.accounts.models import Account
from fullscope.balances.models import Balance
from fullscope.db import SessionLocal
from fullscope.main import app
from fullscope.rates.models import BaseCurrency, ExchangeRate


def wipe_financial_data() -> None:
    """Like a fresh install, but keeps the signed-in account."""
    with SessionLocal() as db:
        for model in (Balance, Account, ExchangeRate, BaseCurrency):
            db.execute(delete(model))
        db.commit()


def fill(client: TestClient) -> None:
    client.put("/api/base-currency", json={"code": "EUR"})
    for name, account_type, currency, balances in [
        ("Savings", "cash", "EUR", {"2026-01-31": "1234.5", "2026-02-28": "1300"}),
        ("Brokerage", "investment", "JPY", {"2026-01-31": "1234"}),
        ("Home loan", "mortgage", "EUR", {}),
    ]:
        form = {"name": name, "type": account_type, "currency": currency}
        account_id = client.post("/api/accounts", json=form).json()["id"]
        for on, amount in balances.items():
            client.put(f"/api/accounts/{account_id}/balances/{on}", json={"amount": amount})
    client.put("/api/rates/JPY/2026-01-01", json={"rate": "0.0061"})


def export(client: TestClient) -> dict[str, Any]:
    response = client.get("/api/export")
    assert response.status_code == 200
    assert response.headers["content-disposition"].startswith(
        'attachment; filename="fullscope-export-'
    )
    return response.json()


def without_time(data: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in data.items() if k != "exported_at"}


def test_empty_install_exports_nothing(signed_in: TestClient) -> None:
    data = export(signed_in)
    assert without_time(data) == {
        "format": "fullscope",
        "version": 6,
        "base_currency": None,
        "accounts": [],
        "rates": [],
        "categories": [],
        "entries": [],
        "imports": [],
        "rules": [],
        "closed_through": None,
        "budget_limits": [],
    }


def test_export_keeps_amounts_and_rates_exact(signed_in: TestClient) -> None:
    fill(signed_in)
    data = export(signed_in)
    accounts = {a["name"]: a for a in data["accounts"]}
    assert accounts["Savings"]["balances"] == [
        {"date": "2026-01-31", "amount": "1234.50"},
        {"date": "2026-02-28", "amount": "1300.00"},
    ]
    assert accounts["Brokerage"]["balances"] == [{"date": "2026-01-31", "amount": "1234"}]
    assert data["rates"] == [{"currency": "JPY", "date": "2026-01-01", "rate": "0.0061"}]


def test_export_then_import_round_trips(signed_in: TestClient) -> None:
    fill(signed_in)
    before = export(signed_in)
    wipe_financial_data()
    assert signed_in.post("/api/import", json=before).status_code == 204
    assert without_time(export(signed_in)) == without_time(before)


def test_export_holds_no_credentials(signed_in: TestClient) -> None:
    fill(signed_in)
    text = signed_in.get("/api/export").text
    for secret in ("owner", "argon2", "password", "token", "session"):
        assert secret not in text


def test_import_into_a_non_empty_install_is_refused(signed_in: TestClient) -> None:
    fill(signed_in)
    data = export(signed_in)
    assert signed_in.post("/api/import", json=data).status_code == 409
    assert without_time(export(signed_in)) == without_time(data)


@pytest.mark.parametrize("leftover", ["account", "rate", "base"])
def test_any_existing_data_blocks_import(signed_in: TestClient, leftover: str) -> None:
    fill(signed_in)
    data = export(signed_in)
    wipe_financial_data()
    signed_in.put("/api/base-currency", json={"code": "EUR"})
    if leftover == "account":
        signed_in.post("/api/accounts", json={"name": "X", "type": "cash", "currency": "EUR"})
    if leftover == "rate":
        signed_in.put("/api/rates/USD/2026-01-01", json={"rate": "1"})
    assert signed_in.post("/api/import", json=data).status_code == 409


def broken(data: dict[str, Any], change: str) -> dict[str, Any]:
    data = copy.deepcopy(data)
    savings = next(a for a in data["accounts"] if a["name"] == "Savings")
    if change == "last amount":
        data["accounts"][-1]["balances"].append({"date": "2026-03-31", "amount": "1.234"})
    elif change == "duplicate name":
        data["accounts"].append({**savings, "name": "SAVINGS"})
    elif change == "currency":
        savings["currency"] = "XYZ"
    elif change == "type":
        savings["type"] = "crypto"
    elif change == "duplicate date":
        savings["balances"].append(savings["balances"][0])
    elif change == "rate":
        data["rates"][0]["rate"] = "0"
    elif change == "amount as number":
        savings["balances"][0]["amount"] = 1234.5
    elif change == "unknown field":
        savings["iban"] = "fake"
    elif change == "date as number":
        savings["balances"][0]["date"] = 86400 * 20000
    elif change == "rate date as number":
        data["rates"][0]["date"] = 86400 * 20000
    return data


@pytest.mark.parametrize(
    "change",
    [
        "last amount",
        "duplicate name",
        "currency",
        "type",
        "duplicate date",
        "rate",
        "amount as number",
        "unknown field",
        "date as number",
        "rate date as number",
    ],
)
def test_a_bad_item_is_named_and_nothing_is_written(signed_in: TestClient, change: str) -> None:
    fill(signed_in)
    data = broken(export(signed_in), change)
    wipe_financial_data()
    response = signed_in.post("/api/import", json=data)
    assert response.status_code == 422
    assert response.json()["detail"].startswith(("accounts.", "rates."))
    assert without_time(export(signed_in))["accounts"] == []
    assert signed_in.get("/api/base-currency").json() == {"code": None}


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (
            {"format": "fullscope", "version": 7},
            "This file was made by a newer Fullscope. Upgrade first.",
        ),
        ({"version": 1, "accounts": []}, "Not a Fullscope export file."),
        ([1, 2], "Not a Fullscope export file."),
        (
            {
                "format": "fullscope",
                "version": True,
                "exported_at": "2026-01-01T00:00:00Z",
                "base_currency": None,
                "accounts": [],
                "rates": [],
            },
            "version: Input should be 1, 2, 3, 4, 5 or 6",
        ),
        ({"format": "fullscope", "version": 1.0}, "version: Input should be 1, 2, 3, 4, 5 or 6"),
        ({"format": "fullscope"}, "version: Input should be 1, 2, 3, 4, 5 or 6"),
    ],
)
def test_wrong_file_is_rejected(signed_in: TestClient, data: object, message: str) -> None:
    response = signed_in.post("/api/import", json=data)
    assert (response.status_code, response.json()["detail"]) == (422, message)


def test_transfer_needs_a_session() -> None:
    client = TestClient(app)
    assert client.get("/api/export").status_code == 401
    assert client.post("/api/import", json={}).status_code == 401
