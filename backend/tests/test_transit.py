"""Money in transit (#138): an own transfer whose two rows have different dates.

Confirming the pair makes two entries through 572.TR, one on each row's date. EUR base; fake
accounts Bank and Savings with 1000.00 each on 28 Feb. Fake data only.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.fake_caixabank import movement
from tests.test_imports_transfers import (
    Import,
    Setup,
    account,
    entries,
    entry,
    into,
    out,
    transfer,
)
from tests.test_transfer_v2 import export, restore


@pytest.fixture
def s(signed_in: TestClient) -> Setup:
    assert signed_in.put("/api/base-currency", json={"code": "EUR"}).status_code == 200
    return Setup(signed_in)


def split(s: Setup) -> tuple[Import, Import]:
    """Bank sends 50.00 on 31 Mar, Savings receives it on 2 Apr; confirmed from Savings."""
    bank = Import(s.client, s.bank, out("31/03/2026", 50))
    savings = Import(s.client, s.savings, into("02/04/2026", 50))
    choice = transfer(savings.row(), s.bank, pair_row_id=bank.row()["id"])
    assert savings.confirm(choice).status_code == 200
    return bank, savings


def postings(client: TestClient, entry_id: int) -> list[tuple[int | None, str | None, str]]:
    return [
        (p["account_id"], p["system_code"], p["amount"])
        for p in entry(client, entry_id)["postings"]
    ]


def net_worth(client: TestClient, on: str) -> dict[str, Any]:
    return client.get("/api/net-worth", params={"on": on}).json()


def in_transit(client: TestClient, on: str) -> list[dict[str, Any]]:
    return [line for line in net_worth(client, on)["lines"] if line["account_id"] is None]


# 1. Same day: one transfer entry, as before:
# test_imports_transfers.test_confirming_a_same_day_pair_of_rows_makes_one_transfer


# 2. Different days: two entries through money in transit, each row linked to its own
def test_a_pair_on_different_days_makes_two_entries_through_transit(s: Setup) -> None:
    bank, savings = split(s)
    arrived, sent = entries(s.client)  # newest first
    assert (sent["template"], sent["date"], sent["account_id"], sent["amount"]) == (
        "transit_out",
        "2026-03-31",
        s.bank,
        "50.00",
    )
    assert (arrived["template"], arrived["date"], arrived["account_id"], arrived["amount"]) == (
        "transit_in",
        "2026-04-02",
        s.savings,
        "50.00",
    )
    assert sent["to_account_id"] is None and sent["category_id"] is None
    assert sorted(postings(s.client, sent["id"]), key=str) == sorted(
        [(s.bank, None, "-50.00"), (None, "572.TR", "50.00")], key=str
    )
    assert sorted(postings(s.client, arrived["id"]), key=str) == sorted(
        [(None, "572.TR", "-50.00"), (s.savings, None, "50.00")], key=str
    )
    assert bank.row()["entry_id"] == sent["id"]
    assert savings.row()["entry_id"] == arrived["id"]


# 3. Pairing with an existing transfer entry still makes no new entry:
# test_imports_transfers.test_a_row_matches_and_links_to_a_transfer_entry_without_a_new_one
# (entry on 4 Mar, row on 5 Mar) covers it.


# 4. Net worth is the single-entry result; money in transit is its own asset line
def test_net_worth_counts_money_in_transit_until_it_arrives(s: Setup) -> None:
    split(s)
    for on in ("2026-03-31", "2026-04-01", "2026-04-02"):
        assert net_worth(s.client, on)["net_worth"] == "2000.00"
    for on in ("2026-03-31", "2026-04-01"):
        [line] = in_transit(s.client, on)
        assert (line["name"], line["kind"], line["currency"], line["value"]) == (
            None,
            "asset",
            "EUR",
            "50.00",
        )
        assert (line["postings"], line["postings_count"]) == ("50.00", 1)
    assert in_transit(s.client, "2026-04-02") == []
    assert in_transit(s.client, "2026-03-30") == []


def test_money_in_transit_in_usd_is_converted_at_that_days_rate(s: Setup) -> None:
    s.client.put("/api/rates/USD/2026-03-01", json={"rate": "0.90"})
    s.client.put("/api/rates/USD/2026-04-01", json={"rate": "0.80"})
    first, second = account(s.client, "Dollars", "USD"), account(s.client, "More dollars", "USD")
    sent = movement("31/03/2026", value_day="31/03/2026", expense=100, currency="USD")
    received = movement("02/04/2026", value_day="02/04/2026", income=100, currency="USD")
    a, b = Import(s.client, first, sent), Import(s.client, second, received)
    assert a.confirm(transfer(a.row(), second, pair_row_id=b.row()["id"])).is_success
    [line] = in_transit(s.client, "2026-03-31")
    assert (line["currency"], line["rate"], line["value"]) == ("USD", "0.90", "90.00")
    [line] = in_transit(s.client, "2026-04-01")
    assert (line["rate"], line["value"]) == ("0.80", "80.00")


def test_allocation_counts_money_in_transit_as_cash(s: Setup) -> None:
    split(s)
    [cash] = s.client.get("/api/allocation", params={"on": "2026-04-01"}).json()["assets"]
    assert (cash["type"], cash["value"], cash["accounts"]) == (
        "cash",
        "2000.00",
        ["Bank", "Savings", None],
    )


# 5. Savings' balance on 31 Mar, before the money arrives, raises no flag
def test_the_receiving_accounts_balance_before_the_money_arrives_is_not_flagged(
    s: Setup,
) -> None:
    fees = s.client.post("/api/categories", json={"name": "Fees", "parent_code": "626"})
    fee = {
        "template": "expense",
        "date": "2026-03-10",
        "account_id": s.savings,
        "amount": "100.00",
        "category_id": fees.json()["id"],
    }
    assert s.client.post("/api/entries", json=fee).status_code == 201
    path = f"/api/accounts/{s.savings}/balances/2026-03-31"
    assert s.client.put(path, json={"amount": "900.00"}).status_code == 200
    split(s)
    assert s.client.get("/api/flags").json() == []


# 6. Undo either import deletes both entries and reopens the other import's row
@pytest.mark.parametrize("undone", ["bank", "savings"])
def test_undoing_either_import_deletes_both_halves(s: Setup, undone: str) -> None:
    fees = s.client.post("/api/categories", json={"name": "Fees", "parent_code": "626"})

    def fee_file_row(day: str, balance: int, amount: int) -> list[object]:
        income, expense = (amount, None) if amount > 0 else (None, -amount)
        return movement(
            day, value_day=day, income=income, expense=expense, balance=balance, label="FEE"
        )

    # Newest first, with a running balance that adds up, so the closing balance is clear.
    bank = Import(
        s.client,
        s.bank,
        fee_file_row("31/03/2026", 948, -50),
        fee_file_row("30/03/2026", 998, -2),
    )
    savings = Import(
        s.client,
        s.savings,
        fee_file_row("02/04/2026", 1048, 50),
        fee_file_row("01/04/2026", 998, -2),
    )
    for batch in (bank, savings):
        fee, _ = batch.rows()
        assert batch.confirm(
            {"row_id": fee["id"], "template": "expense", "category_id": fees.json()["id"]}
        ).is_success
        url = f"/api/imports/{batch.id}/closing-balance"
        assert s.client.put(url, json={"replace": False}).is_success
    sent, received = bank.row(1), savings.row(1)
    assert bank.confirm(transfer(sent, s.savings, pair_row_id=received["id"])).is_success

    gone, kept = (bank, savings) if undone == "bank" else (savings, bank)
    gone.undo()
    templates = [e["template"] for e in entries(s.client)]
    assert templates == ["expense"]  # the kept import's fee
    _, row = kept.rows()
    assert row["entry_id"] is None
    kept_account = s.savings if kept is savings else s.bank
    balances = s.client.get(f"/api/accounts/{kept_account}/balances").json()
    assert len(balances) == 2  # 28 Feb, and the kept import's closing balance


# 7. A half is deleted with its other half, and can't be edited
@pytest.mark.parametrize("half", [0, 1])
def test_deleting_either_half_deletes_both_and_reopens_both_rows(s: Setup, half: int) -> None:
    bank, savings = split(s)
    target = entries(s.client)[half]["id"]
    assert s.client.delete(f"/api/entries/{target}").status_code == 204
    assert entries(s.client) == []
    assert bank.row()["entry_id"] is None and savings.row()["entry_id"] is None


def test_a_half_cannot_be_edited_or_made_by_hand(s: Setup) -> None:
    split(s)
    for made in entries(s.client):
        form = {k: made[k] for k in ("template", "date", "account_id", "amount")}
        response = s.client.put(f"/api/entries/{made['id']}", json=form)
        assert response.status_code == 422
        assert response.json()["detail"] == (
            "Half of an own transfer: delete it or undo the import."
        )
        assert s.client.post("/api/entries", json=form).status_code == 422


# 8. Export and restore keep both halves and their link
def test_export_and_restore_round_trip_both_halves_and_the_link(s: Setup) -> None:
    split(s)
    before = export(s.client)
    halves = [e for e in before["entries"] if e["template"].startswith("transit")]
    assert [e.get("transit_of") for e in halves] == [None, before["entries"].index(halves[0])]
    assert restore(s.client, before).status_code == 204
    assert export(s.client) == before
    assert s.client.delete(f"/api/entries/{entries(s.client)[0]['id']}").status_code == 204
    assert entries(s.client) == []


def test_a_restored_half_without_its_other_half_is_refused(s: Setup) -> None:
    split(s)
    data = export(s.client)
    data["entries"] = [e for e in data["entries"] if e["template"] != "transit_in"]
    response = restore(s.client, data)
    assert response.status_code == 422


# Same as last time: a half is suggested as the transfer it is
def test_a_later_row_with_the_same_label_is_suggested_as_a_transfer(s: Setup) -> None:
    split(s)
    again = Import(s.client, s.bank, out("30/04/2026", 70))
    suggestion = again.row()["suggestion"]
    assert (suggestion["template"], suggestion["to_account_id"], suggestion["source"]) == (
        "transfer",
        s.savings,
        "last_time",
    )
