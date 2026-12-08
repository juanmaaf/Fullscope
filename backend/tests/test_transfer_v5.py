"""Export version 5: a fund's ISIN and units, and the fund on a 133 posting (#203, ADR-0018).
EUR base; fake data only."""

import copy
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.test_transfer import without_time
from tests.test_transfer_v2 import export, restore


@pytest.fixture
def api(signed_in: TestClient) -> TestClient:
    assert signed_in.put("/api/base-currency", json={"code": "EUR"}).status_code == 200
    return signed_in


def fill(client: TestClient) -> dict[str, Any]:
    """A bank account and a fund with a buy (a transfer); returns the export."""
    ids: dict[str, int] = {}
    for name, account_type in [("Bank", "cash"), ("World fund", "investment")]:
        form = {"name": name, "type": account_type, "currency": "EUR"}
        ids[name] = client.post("/api/accounts", json=form).json()["id"]
    buy = {
        "date": "2026-03-05",
        "template": "transfer",
        "account_id": ids["Bank"],
        "to_account_id": ids["World fund"],
        "amount": "1000.00",
    }
    assert client.post("/api/entries", json=buy).status_code == 201
    return export(client)


def with_reference(data: dict[str, Any]) -> dict[str, Any]:
    """The same file with the fund's ISIN and units set."""
    data = copy.deepcopy(data)
    fund = next(a for a in data["accounts"] if a["name"] == "World fund")
    fund["isin"], fund["units"] = "IE00B0000001", "12.345678"
    return data


def a_133_posting(data: dict[str, Any], fund: str | None) -> dict[str, Any]:
    """The same file with the buy's bank leg turned into a 133 posting naming `fund`."""
    data = copy.deepcopy(data)
    leg = data["entries"][0]["postings"][0]
    assert leg["account"] == "Bank"
    leg.update(account=None, system_code="133", fund=fund)
    return data


def refused(client: TestClient, data: dict[str, Any], where: str) -> None:
    response = restore(client, data)
    assert response.status_code == 422
    assert response.json()["detail"].startswith(f"{where}:"), response.json()["detail"]
    after = export(client)  # nothing written
    assert (after["base_currency"], after["accounts"], after["entries"]) == (None, [], [])


# 1. Round trip
def test_export_restore_export_gives_the_same_file(api: TestClient) -> None:
    before = with_reference(fill(api))
    assert before["version"] == 5
    assert [(a["name"], a["isin"], a["units"]) for a in before["accounts"]] == [
        ("Bank", None, None),
        ("World fund", "IE00B0000001", "12.345678"),
    ]
    assert [p["fund"] for p in before["entries"][0]["postings"]] == [None, None]
    assert restore(api, before).status_code == 204
    assert without_time(export(api)) == without_time(before)


# 2. Older files
def test_a_version_4_file_without_the_new_fields_still_imports(api: TestClient) -> None:
    data = fill(api)
    for account in data["accounts"]:
        del account["isin"], account["units"]
    for entry in data["entries"]:
        for posting in entry["postings"]:
            del posting["fund"]
    assert restore(api, {**data, "version": 4}).status_code == 204
    after = export(api)
    assert [(a["isin"], a["units"]) for a in after["accounts"]] == [(None, None), (None, None)]
    assert len(after["entries"]) == 1


# 3. Wrong items: refused, nothing written
def test_a_133_posting_naming_a_missing_fund_is_refused(api: TestClient) -> None:
    refused(api, a_133_posting(fill(api), "Nope"), "entries.0.postings.0")


def test_a_133_posting_naming_an_account_that_is_not_a_fund_is_refused(api: TestClient) -> None:
    refused(api, a_133_posting(fill(api), "Bank"), "entries.0.postings.0")


def test_a_133_posting_without_a_fund_is_refused(api: TestClient) -> None:
    refused(api, a_133_posting(fill(api), None), "entries.0")


def test_a_fund_on_a_posting_other_than_133_is_refused(api: TestClient) -> None:
    data = fill(api)
    data["entries"][0]["postings"][0]["fund"] = "World fund"
    refused(api, data, "entries.0")


@pytest.mark.parametrize(
    ("field", "value"),
    [("isin", "IE00B000000"), ("isin", "ie00b0000001"), ("units", "-1"), ("units", "1,5")],
)
def test_a_wrong_isin_or_units_is_refused(api: TestClient, field: str, value: str) -> None:
    data = with_reference(fill(api))
    data["accounts"][1][field] = value
    refused(api, data, f"accounts.1.{field}")


@pytest.mark.parametrize("field", ["isin", "units", "fund"])
def test_a_version_4_file_with_a_version_5_field_is_refused(api: TestClient, field: str) -> None:
    data = fill(api)
    item = data["entries"][0]["postings"][0] if field == "fund" else data["accounts"][0]
    for account in data["accounts"]:
        del account["isin"], account["units"]
    for posting in data["entries"][0]["postings"]:
        del posting["fund"]
    item[field] = None  # even null: a version 4 file has no such field
    response = restore(api, {**data, "version": 4})
    assert response.status_code == 422
    assert response.json()["detail"] == "version: a version 4 file has no isin, units or fund."
