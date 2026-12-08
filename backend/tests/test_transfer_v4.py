"""Export version 4: budget limits (#189, ADR-0023). EUR base; fake data only."""

import copy
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.test_transfer_v2 import export, restore


@pytest.fixture
def api(signed_in: TestClient) -> TestClient:
    assert signed_in.put("/api/base-currency", json={"code": "EUR"}).status_code == 200
    return signed_in


def limit(client: TestClient, month: str, amount: str | None, **target: Any) -> None:
    body = {"month": month, "amount": amount, **target}
    assert client.put("/api/budgets/limits", json=body).status_code == 200


def fill(client: TestClient) -> dict[str, Any]:
    """A category limit, a line limit, and its removal; returns the export."""
    food = client.post("/api/categories", json={"name": "Food", "parent_code": "602"}).json()
    limit(client, "2026-03", "100.00", category_id=food["id"])
    limit(client, "2026-03", "50.00", line="629.EF")
    limit(client, "2026-06", None, line="629.EF")
    return export(client)


# 1. Round trip
def test_export_restore_export_gives_the_same_file(api: TestClient) -> None:
    before = fill(api)
    assert before["version"] == 5
    assert before["budget_limits"] == [  # lines first, then categories, each by month
        {"category": None, "line": "629.EF", "month": "2026-03", "amount": "50.00"},
        {"category": None, "line": "629.EF", "month": "2026-06", "amount": None},
        {
            "category": {"default_key": None, "name": "Food"},
            "line": None,
            "month": "2026-03",
            "amount": "100.00",
        },
    ]
    assert restore(api, before).status_code == 204
    assert export(api) == before
    bars = api.get("/api/budgets", params={"month": "2026-04"}).json()["bars"]
    assert sorted((b["line"] or "", b["limit"]) for b in bars) == [
        ("", "100.00"),
        ("629.EF", "50.00"),
    ]


# 2. Older files
def test_a_version_3_file_restores_with_no_limits(api: TestClient) -> None:
    data = fill(api)
    del data["budget_limits"]
    assert restore(api, {**data, "version": 3}).status_code == 204
    assert export(api)["budget_limits"] == []


def test_a_version_3_file_with_limits_or_a_version_4_without_is_refused(api: TestClient) -> None:
    data = fill(api)
    assert restore(api, {**data, "version": 3}).status_code == 422
    del data["budget_limits"]
    assert restore(api, data).status_code == 422


# 3. Wrong items: refused, nothing written
@pytest.mark.parametrize(
    ("item", "where"),
    [
        (
            {"category": None, "line": "681", "month": "2026-03", "amount": "1.00"},
            "budget_limits.0",
        ),
        (
            {"category": None, "line": "602", "month": "2026-03", "amount": "0.00"},
            "budget_limits.0",
        ),
        (
            {"category": None, "line": "602", "month": "2026-03", "amount": "1.001"},
            "budget_limits.0",
        ),
        (
            {
                "category": {"default_key": None, "name": "Food"},
                "line": "602",
                "month": "2026-03",
                "amount": "1.00",
            },
            "budget_limits.0",
        ),
        (
            {
                "category": {"default_key": None, "name": "Nope"},
                "line": None,
                "month": "2026-03",
                "amount": "1.00",
            },
            "budget_limits.0",
        ),
        (
            {"category": None, "line": "602", "month": "2026-13", "amount": "1.00"},
            "budget_limits.0.month",
        ),
    ],
)
def test_a_wrong_limit_is_refused_and_nothing_is_written(
    api: TestClient, item: dict[str, Any], where: str
) -> None:
    data = fill(api)
    wrong = copy.deepcopy(data)
    wrong["budget_limits"] = [item]
    response = restore(api, wrong)
    assert response.status_code == 422
    assert response.json()["detail"].startswith(f"{where}:")
    after = export(api)  # the install stays as it was before the restore: empty
    assert (after["base_currency"], after["accounts"], after["budget_limits"]) == (None, [], [])


def test_an_income_category_or_a_second_limit_the_same_month_is_refused(api: TestClient) -> None:
    data = fill(api)
    pay = {"default_key": None, "name": "Pay"}
    data["categories"].append(
        {"default_key": None, "name": "Pay", "parent_code": "705", "hidden": False}
    )
    income = {
        **copy.deepcopy(data),
        "budget_limits": [{"category": pay, "line": None, "month": "2026-03", "amount": "1.00"}],
    }
    assert restore(api, income).status_code == 422
    twice = copy.deepcopy(data)
    twice["budget_limits"].append(
        {"category": None, "line": "629.EF", "month": "2026-03", "amount": "9.00"}
    )
    response = restore(api, twice)
    assert (
        response.json()["detail"]
        == "budget_limits.3: a second limit for the same target and month."
    )


def test_a_limit_without_a_base_currency_is_refused(api: TestClient) -> None:
    data = fill(api)
    data["base_currency"] = None
    data["rates"] = []
    assert restore(api, data).json()["detail"].startswith("budget_limits.0")
