"""Export version 3: imports, rules and the closed-through date (#155).

EUR base; fake accounts Bank and Savings with 1000.00 each on 28 February. Fake data only.
"""

import copy
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.fake_caixabank import movement, xlsx
from tests.test_imports_transfers import Import, Setup, entries, transfer
from tests.test_transfer_v2 import export, restore, without_version_5

FEE = movement("01/03/2026", expense=2, balance=998, label="FEE")
SENT = movement("02/03/2026", expense=50, balance=948, label="TRANSFER TO SAVINGS")
SHOP = movement("03/03/2026", expense=10, balance=938, label="SHOP C")
RECEIVED = movement("02/03/2026", income=50, balance=1050, label="TRANSFER FROM BANK")
SHOP_AGAIN = movement("03/03/2026", expense=10, balance=938, label="SHOP C", extra=("NEW",))
SALARY = movement("04/03/2026", income=100, balance=1038, label="SALARY")


@pytest.fixture
def s(signed_in: TestClient) -> Setup:
    assert signed_in.put("/api/base-currency", json={"code": "EUR"}).status_code == 200
    return Setup(signed_in)


def upload(client: TestClient, account_id: int, *rows: list[object]) -> dict[str, Any]:
    url = f"/api/accounts/{account_id}/imports?source=caixabank"
    return client.post(url, content=xlsx(list(rows))).json()


def fill(s: Setup) -> tuple[Import, Import, Import]:
    """Bank's first file: a fee, a transfer to Savings, a skipped purchase, its balance.
    Savings' file: the transfer, confirmed as the pair. Bank's second file: the purchase
    again with other text (a conflict) and a salary, with its own closing balance."""
    c = s.client
    fees = c.post("/api/categories", json={"name": "Fees", "parent_code": "626"}).json()["id"]
    first = Import(c, s.bank, SHOP, SENT, FEE)  # newest first, as the bank exports it
    fee, sent, shop = first.rows()
    assert first.confirm({"row_id": fee["id"], "template": "expense", "category_id": fees})
    assert c.post(f"/api/imports/{first.id}/skip", json={"row_ids": [shop["id"]]}).is_success
    assert c.put(f"/api/imports/{first.id}/closing-balance", json={"replace": False}).is_success
    savings = Import(c, s.savings, RECEIVED)
    choice = transfer(savings.row(), s.bank, pair_row_id=sent["id"])
    assert savings.confirm(choice).status_code == 200
    second = Import(c, s.bank, SALARY, SHOP_AGAIN)
    assert second.row()["conflict_with_id"] == shop["id"]
    assert c.put(f"/api/imports/{second.id}/closing-balance", json={"replace": False}).is_success
    for text in ("FEE", "SHOP", "MARKET"):
        assert c.post("/api/rules", json={"text": text, "category_id": fees}).status_code == 201
    assert c.put("/api/close", json={"through": "2026-01-31"}).status_code == 200
    return first, savings, second


# 1. Round trip
def test_export_restore_export_gives_the_same_file(s: Setup) -> None:
    fill(s)
    before = export(s.client)
    assert before["version"] == 5
    assert before["closed_through"] == "2026-01-31"
    assert [r["text"] for r in before["rules"]] == ["FEE", "SHOP", "MARKET"]
    first, savings, second = before["imports"]
    assert (first["account"], first["balance_date"], second["balance_date"]) == (
        "Bank",
        "2026-03-03",
        "2026-03-04",
    )
    assert [(r["label"], r["skipped"], r["linked"]) for r in first["rows"]] == [
        ("FEE", False, False),
        ("TRANSFER TO SAVINGS", False, True),
        ("SHOP C", True, False),
    ]
    assert savings["rows"][0]["entry"] == first["rows"][1]["entry"] is not None
    assert second["rows"][0]["conflict_with"] == [0, 2]
    assert "hash" not in first["rows"][0]
    assert restore(s.client, before).status_code == 204
    assert export(s.client) == before


# 2. A file already imported stays imported
def test_after_a_restore_a_file_already_imported_stages_no_rows(s: Setup) -> None:
    fill(s)
    assert restore(s.client, export(s.client)).status_code == 204
    bank = s.client.get("/api/accounts").json()
    bank_id = next(a["id"] for a in bank if a["name"] == "Bank")
    savings_id = next(a["id"] for a in bank if a["name"] == "Savings")
    assert upload(s.client, bank_id, SHOP, SENT, FEE)["new"] == 0
    assert upload(s.client, bank_id, SALARY, SHOP_AGAIN)["new"] == 0
    assert upload(s.client, savings_id, RECEIVED)["new"] == 0


# 3. Undo works the same after a restore
def test_undo_after_a_restore_matches_undo_before_it(s: Setup) -> None:
    _, savings, second = fill(s)
    before = export(s.client)
    savings.undo()
    second.undo()
    expected = export(s.client)
    assert restore(s.client, before).status_code == 204
    for batch in s.client.get("/api/imports").json()[:2]:  # newest first: Bank's 2nd, Savings'
        assert s.client.delete(f"/api/imports/{batch['id']}").status_code == 204
    assert export(s.client) == expected
    # Bank's first import still uses the transfer (#137), and the fee
    assert [e["template"] for e in entries(s.client)] == ["transfer", "expense"]


# 4. Older files
def test_a_version_2_file_imports_with_no_imports_rules_or_close(s: Setup) -> None:
    fill(s)
    data = export(s.client)
    for key in ("imports", "rules", "closed_through", "budget_limits"):
        del data[key]
    assert restore(s.client, {**without_version_5(data), "version": 2}).status_code == 204
    after = export(s.client)
    assert (after["imports"], after["rules"], after["closed_through"]) == ([], [], None)
    assert s.client.get("/api/close").json() == {"closed_through": None}


def test_a_version_2_file_with_imports_is_refused(s: Setup) -> None:
    fill(s)
    data = export(s.client)
    del data["closed_through"]
    response = restore(s.client, {**data, "version": 2})
    assert response.status_code == 422


# 5. Refused, nothing written, the error names the item
def _set(path: list[Any], value: Any) -> Callable[[dict[str, Any]], None]:
    def change(data: dict[str, Any]) -> None:
        target = data
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return change


def _point_savings_row_at_the_fee(data: dict[str, Any]) -> None:
    """Undo would then delete Bank's fee, an entry not on Savings."""
    data["imports"][1]["rows"][0]["entry"] = data["imports"][0]["rows"][0]["entry"]


@pytest.mark.parametrize(
    ("change", "where"),
    [
        (_set(["imports", 0, "rows", 1, "entry"], 99), "imports.0.rows.1.entry"),
        (_set(["rules", 0, "category"], {"name": "Nope"}), "rules.0"),
        (_set(["closed_through"], "2026-01-30"), "closed_through"),
        (_set(["imports", 0, "balance_date"], "2026-03-02"), "imports.0.balance_date"),
        (
            _set(["imports", 0, "rows", 0, "conflict_with"], [2, 0]),
            "imports.0.rows.0.conflict_with",
        ),
        (_set(["imports", 0, "account"], "Nope"), "imports.0"),
        (_set(["imports", 0, "rows", 0, "repeat"], -1), "imports.0.rows.0.repeat"),
        (_point_savings_row_at_the_fee, "imports.1.rows.0.entry"),
    ],
)
def test_a_wrong_item_is_refused_and_nothing_is_written(
    s: Setup, change: Callable[[dict[str, Any]], None], where: str
) -> None:
    fill(s)
    data = copy.deepcopy(export(s.client))
    change(data)
    response = restore(s.client, data)
    assert response.status_code == 422
    assert response.json()["detail"].startswith(where)
    assert s.client.get("/api/accounts").json() == []
    assert s.client.get("/api/rules").json() == []


# 6. Identical rows keep apart
def test_identical_rows_restore_and_are_still_found(s: Setup) -> None:
    twin = movement("05/03/2026", expense=0, income=None, balance=1000, label="CHECK")
    assert upload(s.client, s.bank, twin, twin)["new"] == 2
    assert upload(s.client, s.bank, twin, twin, twin)["new"] == 1
    assert restore(s.client, export(s.client)).status_code == 204
    [bank] = [a["id"] for a in s.client.get("/api/accounts").json() if a["name"] == "Bank"]
    assert upload(s.client, bank, twin, twin)["new"] == 0
    assert upload(s.client, bank, twin, twin, twin)["new"] == 0
    assert upload(s.client, bank, twin, twin, twin, twin)["new"] == 1


def test_identical_rows_keep_their_count_after_an_undo(s: Setup) -> None:
    """Undoing the first file leaves only the second copy stored: a restore mustn't count it
    as the first, or the first file's row could never be imported again."""
    twin = movement("05/03/2026", income=10, balance=1010, label="REFUND")
    first = upload(s.client, s.bank, twin)
    assert upload(s.client, s.bank, twin, twin)["new"] == 1
    assert s.client.delete(f"/api/imports/{first['batch']['id']}").status_code == 204
    assert restore(s.client, export(s.client)).status_code == 204
    [bank] = [a["id"] for a in s.client.get("/api/accounts").json() if a["name"] == "Bank"]
    assert upload(s.client, bank, twin)["new"] == 1
