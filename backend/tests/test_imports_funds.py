"""Staging the Inversis funds operations file (#204, ADR-0025). Fake files only."""

from dataclasses import asdict
from datetime import UTC, date, datetime
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from fullscope.db import SessionLocal
from fullscope.entries import service as entries_service
from fullscope.imports.core import StagedRow, row_hash
from fullscope.imports.models import FundRowEntry, ImportBatch, ImportRow, StagedFundRow
from fullscope.journal.models import Entry
from tests.fake_inversis_funds import html, operation
from tests.test_imports_api import account, detail
from tests.test_transfer import without_time
from tests.test_transfer_v2 import export, restore

BUY = operation("2026-03-02", order="1")
OUT = operation("2026-03-10", order="2", kind="BAJA IIC SWITCH", amount="100.00")
IN = operation("2026-03-09", order="3", kind="ALTA IIC SWITCH", isin="IE0000000002")


def send(client: TestClient, account_id: int, rows: list[str]) -> httpx2.Response:
    url = f"/api/accounts/{account_id}/imports?source=inversis_funds"
    return client.post(url, content=html(rows))


def staged(client: TestClient, rows: list[str]) -> tuple[int, dict[str, Any]]:
    """A cash account with the file imported: its id and the batch's detail."""
    cash = account(client)
    batch = send(client, cash, rows).json()["batch"]
    return cash, detail(client, batch["id"])


# 1. Upload and list
def test_an_upload_stages_every_row_with_the_file_s_columns(signed_in: TestClient) -> None:
    cash, batch = staged(signed_in, [OUT, BUY, IN])
    assert (batch["account_id"], batch["source"], batch["rows"]) == (cash, "inversis_funds", [])
    assert (batch["first_date"], batch["last_date"]) == ("2026-03-02", "2026-03-10")
    assert (batch["row_count"], batch["to_review"]) == (3, 3)
    assert (batch["closing_balance"], batch["balance_misses"]) == (None, [])
    assert [row["order_number"] for row in batch["fund_rows"]] == ["2", "1", "3"]
    assert {k: v for k, v in batch["fund_rows"][1].items() if k != "id"} == {
        "operation_date": "2026-03-02",
        "settlement_date": "2026-03-04",
        "order_number": "1",
        "market": "FONDOS EXTRANJEROS",
        "kind": "SUSCRIPCION",
        "operation": "buy",
        "isin": "IE0000000001",
        "fund": "EXAMPLE GLOBAL INDEX FUND EUR ACC",
        "units": "12.3456789",
        "price": "24.30000000",
        "amount": "300.00",
        "entry_ids": [],
        "skipped": False,
        "buy": {"accounts": [], "pair": None, "pairs": [], "conflict": None},
    }


def test_a_type_it_doesn_t_know_is_staged_without_an_operation(signed_in: TestClient) -> None:
    _, batch = staged(signed_in, [operation(kind="REEMBOLSO FALSO")])
    [row] = batch["fund_rows"]
    assert (row["kind"], row["operation"]) == ("REEMBOLSO FALSO", None)


def test_a_file_in_another_currency_than_the_account_is_refused(signed_in: TestClient) -> None:
    response = send(signed_in, account(signed_in, "USD"), [BUY])
    assert response.status_code == 422
    assert response.json()["detail"] == "Row 3, column Divisa: not the account's currency, USD"
    assert signed_in.get("/api/imports").json() == []


# 2. Identity: the order number
def test_the_same_file_twice_adds_nothing(signed_in: TestClient) -> None:
    cash, _ = staged(signed_in, [BUY, OUT])
    assert send(signed_in, cash, [BUY, OUT]).json() == {
        "batch": None,
        "new": 0,
        "already_imported": 2,
        "conflicts": 0,
        "changed": [],
    }


def test_an_overlapping_file_stages_only_the_new_order_numbers(signed_in: TestClient) -> None:
    cash, _ = staged(signed_in, [BUY, OUT])
    body = send(signed_in, cash, [OUT, IN]).json()
    assert (body["new"], body["already_imported"]) == (1, 1)
    rows = detail(signed_in, body["batch"]["id"])["fund_rows"]
    assert [row["order_number"] for row in rows] == ["3"]


def test_the_same_file_under_another_account_adds_nothing(signed_in: TestClient) -> None:
    staged(signed_in, [BUY, OUT])
    body = send(signed_in, account(signed_in, name="Other"), [BUY, OUT]).json()
    assert (body["batch"], body["already_imported"]) == (None, 2)


def test_a_known_order_with_another_amount_is_listed_not_inserted(signed_in: TestClient) -> None:
    cash, batch = staged(signed_in, [BUY])
    body = send(signed_in, cash, [operation("2026-03-02", order="1", amount="310.00")]).json()
    assert (body["batch"], body["new"], body["already_imported"]) == (None, 0, 0)
    assert body["changed"] == ["1"]
    assert detail(signed_in, batch["id"])["fund_rows"][0]["amount"] == "300.00"


def test_trailing_zeros_are_not_a_change(signed_in: TestClient) -> None:
    cash, _ = staged(signed_in, [BUY])
    body = send(signed_in, cash, [operation("2026-03-02", order="1", price="24.3")]).json()
    assert (body["already_imported"], body["changed"]) == (1, [])


def test_an_order_number_repeated_in_the_file_is_refused(signed_in: TestClient) -> None:
    response = send(signed_in, account(signed_in), [BUY, BUY])
    assert response.status_code == 422
    assert response.json()["detail"] == "Row 4, column Operación (número): repeated in the file"


# 3. Skip and undo
def test_a_row_can_be_skipped_and_brought_back(signed_in: TestClient) -> None:
    _, batch = staged(signed_in, [BUY, OUT])
    url, ids = f"/api/imports/{batch['id']}", {"row_ids": [batch["fund_rows"][0]["id"]]}
    after = signed_in.post(f"{url}/skip", json=ids).json()
    assert ([row["skipped"] for row in after["fund_rows"]], after["to_review"]) == (
        [True, False],
        1,
    )
    after = signed_in.post(f"{url}/unskip", json=ids).json()
    assert after["to_review"] == 2


def test_undo_then_the_same_file_is_all_new(signed_in: TestClient) -> None:
    cash, batch = staged(signed_in, [BUY, OUT])
    assert signed_in.delete(f"/api/imports/{batch['id']}").status_code == 204
    assert send(signed_in, cash, [BUY, OUT]).json()["new"] == 2


def linked_buy(client: TestClient, *, cash_row: bool) -> tuple[int, int, int]:
    """A buy's fund row that created a transfer; with `cash_row`, a cash import's row links to
    it too. Confirming is a later PR, so the links are written here. Returns the fund batch,
    the cash batch (0: none) and the entry."""
    cash, batch = staged(client, [BUY])
    form = {"name": "Fund", "type": "investment", "currency": "EUR"}
    fund = client.post("/api/accounts", json=form).json()["id"]
    transfer = {
        "date": "2026-03-04",
        "template": "transfer",
        "account_id": cash,
        "to_account_id": fund,
        "amount": "300.00",
    }
    entry = client.post("/api/entries", json=transfer).json()["id"]
    with SessionLocal() as db:
        db.add(FundRowEntry(fund_row_id=batch["fund_rows"][0]["id"], entry_id=entry))
        cash_batch = ImportBatch(
            account_id=cash,
            source="inversis",
            first_date=date(2026, 3, 4),
            last_date=date(2026, 3, 4),
            balance_misses=[],
            created_at=datetime.now(UTC),
        )
        if cash_row:
            row = StagedRow(date(2026, 3, 4), date(2026, 3, 4), "SUSCRIPCION IIC", "", -30000, 0)
            cash_batch.rows.append(
                ImportRow(
                    position=0,
                    **asdict(row),
                    hash=row_hash(cash, row, 0),
                    entry_id=entry,
                    linked=True,
                )
            )
            db.add(cash_batch)
        db.commit()
        return batch["id"], cash_batch.id if cash_row else 0, entry


def entry_exists(entry_id: int) -> bool:
    with SessionLocal() as db:
        return db.get(Entry, entry_id) is not None


def test_undo_deletes_the_entry_a_fund_row_created(signed_in: TestClient) -> None:
    funds, _, entry = linked_buy(signed_in, cash_row=False)
    assert detail(signed_in, funds)["to_review"] == 0
    assert signed_in.delete(f"/api/imports/{funds}").status_code == 204
    assert not entry_exists(entry)


@pytest.mark.parametrize("funds_first", [True, False])
def test_undoing_one_import_keeps_the_entry_for_the_other(
    signed_in: TestClient, funds_first: bool
) -> None:
    funds, cash, entry = linked_buy(signed_in, cash_row=True)
    first, second = (funds, cash) if funds_first else (cash, funds)
    assert signed_in.delete(f"/api/imports/{first}").status_code == 204
    assert entry_exists(entry)
    assert signed_in.delete(f"/api/imports/{second}").status_code == 204
    assert not entry_exists(entry)


def test_undo_with_an_entry_in_a_closed_month_asks_first(signed_in: TestClient) -> None:
    funds, _, entry = linked_buy(signed_in, cash_row=False)
    closed = signed_in.put("/api/close", json={"through": "2026-03-31"})
    assert closed.status_code < 300, closed.text
    assert signed_in.delete(f"/api/imports/{funds}").status_code == 409
    assert entry_exists(entry)


def test_deleting_the_entry_reopens_the_fund_row(signed_in: TestClient) -> None:
    funds, _, entry = linked_buy(signed_in, cash_row=False)
    with SessionLocal() as db:
        entries_service.delete_entry(db, entry)
    assert detail(signed_in, funds)["to_review"] == 1


def test_a_confirmed_row_can_t_be_skipped(signed_in: TestClient) -> None:
    funds, _, _ = linked_buy(signed_in, cash_row=False)
    ids = {"row_ids": [detail(signed_in, funds)["fund_rows"][0]["id"]]}
    assert signed_in.post(f"/api/imports/{funds}/skip", json=ids).status_code == 422


# 4. Export version 6
def test_export_and_restore_keep_rows_links_and_skips(signed_in: TestClient) -> None:
    linked_buy(signed_in, cash_row=True)
    cash = signed_in.get("/api/imports").json()[0]["account_id"]
    batch = send(signed_in, cash, [OUT, IN]).json()["batch"]
    row = detail(signed_in, batch["id"])["fund_rows"][0]["id"]
    signed_in.post(f"/api/imports/{batch['id']}/skip", json={"row_ids": [row]})

    before = export(signed_in)
    assert before["version"] == 6
    rows = [r for item in before["imports"] for r in item["fund_rows"]]
    assert [(r["order_number"], r["skipped"], r["entries"]) for r in rows] == [
        ("1", False, [{"entry": 0, "linked": False}]),
        ("2", True, []),
        ("3", False, []),
    ]
    assert restore(signed_in, before).status_code == 204
    assert without_time(export(signed_in)) == without_time(before)
    cash = signed_in.get("/api/imports").json()[0]["account_id"]
    assert send(signed_in, cash, [BUY, OUT, IN]).json()["already_imported"] == 3


def test_tiny_units_and_a_zero_price_stay_plain_text(signed_in: TestClient) -> None:
    _, batch = staged(signed_in, [operation(units="0.00000001", price="0.00000000")])
    [row] = batch["fund_rows"]
    assert (row["units"], row["price"]) == ("0.00000001", "0.00000000")
    before = export(signed_in)
    [exported] = before["imports"][0]["fund_rows"]
    assert (exported["units"], exported["price"]) == ("0.00000001", "0.00000000")
    assert restore(signed_in, before).status_code == 204
    assert without_time(export(signed_in)) == without_time(before)


@pytest.mark.parametrize(
    ("change", "where"),
    [
        ({"isin": "IE000000001"}, "imports.0.fund_rows.0.isin"),
        ({"order_number": "A1"}, "imports.0.fund_rows.0.order_number"),
        ({"currency": "USD"}, "imports.0.fund_rows.0.currency"),
        ({"amount": "-300.00"}, "imports.0.fund_rows.0.amount"),
        ({"amount": "300.001"}, "imports.0.fund_rows.0.amount"),
        ({"units": "0.00"}, "imports.0.fund_rows.0.units"),
        ({"units": "1.123456789"}, "imports.0.fund_rows.0.units"),
        ({"kind": ""}, "imports.0.fund_rows.0.kind"),
        ({"fund": ""}, "imports.0.fund_rows.0.fund"),
        ({"entries": [{"entry": 9, "linked": False}]}, "imports.0.fund_rows.0.entries"),
    ],
)
def test_a_wrong_fund_row_is_refused(
    signed_in: TestClient, change: dict[str, Any], where: str
) -> None:
    staged(signed_in, [BUY])
    data = export(signed_in)
    data["imports"][0]["fund_rows"][0].update(change)
    response = restore(signed_in, data)
    assert response.status_code == 422
    assert response.json()["detail"].startswith(where), response.json()["detail"]
    with SessionLocal() as db:
        assert db.scalar(select(StagedFundRow.id)) is None


def test_a_repeated_order_number_in_an_export_is_refused(signed_in: TestClient) -> None:
    staged(signed_in, [BUY])
    data = export(signed_in)
    data["imports"][0]["fund_rows"] *= 2
    assert restore(signed_in, data).status_code == 422


def test_fund_rows_on_a_cash_import_are_refused(signed_in: TestClient) -> None:
    staged(signed_in, [BUY])
    data = export(signed_in)
    data["imports"][0]["source"] = "inversis"
    assert restore(signed_in, data).status_code == 422


def test_a_version_5_file_has_no_fund_rows(signed_in: TestClient) -> None:
    staged(signed_in, [BUY])
    data = export(signed_in)
    response = restore(signed_in, {**data, "version": 5})
    assert response.json()["detail"] == "version: a version 5 file has no fund_rows."
    data["imports"] = []
    assert restore(signed_in, {**data, "version": 5}).status_code == 204
