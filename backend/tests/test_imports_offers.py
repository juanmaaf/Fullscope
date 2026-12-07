"""The file's balance offered on a day with a recorded balance (#180). Fake data only.

EUR base; Bank has 1000.00 on 28 February. The fake March file, oldest first:
1 Mar +100 -> 1100.00, 2 Mar -12.50 -> 1087.50, 3 Mar +5 -> 1092.50, 4 Mar -50 -> 1042.50.
"""

from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from tests.fake_caixabank import movement, xlsx
from tests.test_imports_confirm import MARCH, account, balances, category, put_balance
from tests.test_transfer_v2 import export, restore

CONFIRM = {"confirm_closed": "true"}


@pytest.fixture
def api(signed_in: TestClient) -> TestClient:
    assert signed_in.put("/api/base-currency", json={"code": "EUR"}).status_code == 200
    return signed_in


class Bank:
    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.id = account(client, "Bank")
        put_balance(client, self.id, "2026-02-28", "1000.00")

    def upload(self, rows: list[list[object]] = MARCH) -> int:
        url = f"/api/accounts/{self.id}/imports?source=caixabank"
        return self.client.post(url, content=xlsx(rows)).json()["batch"]["id"]

    def offers(self, batch: int) -> list[dict[str, Any]]:
        return self.client.get(f"/api/imports/{batch}").json()["balance_offers"]

    def answer(self, batch: int, on: str, accept: bool, **params: str) -> httpx2.Response:
        url = f"/api/imports/{batch}/balance-offers/{on}"
        return self.client.put(url, json={"accept": accept}, params=params)

    def balance(self, on: str) -> str:
        return next(b["amount"] for b in balances(self.client, self.id) if b["date"] == on)

    def flags(self) -> list[dict[str, Any]]:
        return self.client.get("/api/flags", params={"account_id": self.id}).json()


@pytest.fixture
def bank(api: TestClient) -> Bank:
    return Bank(api)


# 1. A start-of-day balance typed on the file's first day
def test_accepting_the_offer_removes_the_gap_on_that_day(bank: Bank) -> None:
    put_balance(bank.client, bank.id, "2026-03-01", "1000.00")  # the day's opening
    batch = bank.upload()
    assert bank.offers(batch) == [
        {"date": "2026-03-01", "recorded": "1000.00", "file": "1100.00", "status": "open"}
    ]
    salary = category(bank.client, "Salary", "705")
    row = bank.client.get(f"/api/imports/{batch}").json()["rows"][0]
    choice = {"row_id": row["id"], "template": "income", "category_id": salary}
    assert bank.client.post(f"/api/imports/{batch}/confirm", json={"rows": [choice]}).is_success
    assert [(f["to"], f["amount"]) for f in bank.flags()] == [("2026-03-01", "-100.00")]

    assert bank.answer(batch, "2026-03-01", accept=True).status_code == 204
    assert bank.balance("2026-03-01") == "1100.00"
    assert bank.offers(batch)[0]["status"] == "accepted"
    assert bank.flags() == []


# 2 and 8. Compared in exact minor units
def test_an_equal_balance_gets_no_offer_and_one_cent_off_does(bank: Bank) -> None:
    put_balance(bank.client, bank.id, "2026-03-01", "1100.00")
    put_balance(bank.client, bank.id, "2026-03-02", "1087.49")
    assert bank.offers(bank.upload()) == [
        {"date": "2026-03-02", "recorded": "1087.49", "file": "1087.50", "status": "open"}
    ]


# 3. A day whose closing isn't single
def test_a_day_that_misses_or_has_two_possible_closings_gets_no_offer(bank: Bank) -> None:
    put_balance(bank.client, bank.id, "2026-03-01", "1.00")
    put_balance(bank.client, bank.id, "2026-03-02", "1.00")
    rows = [  # newest first: 1 Mar could end at 110 or 100; 2 Mar misses its balance
        movement("03/03/2026", expense=1, balance=50, label="LAST"),
        movement("02/03/2026", expense=10, balance=80, label="MISS"),
        movement("01/03/2026", expense=10, balance=100, label="OUT"),
        movement("01/03/2026", income=10, balance=110, label="IN"),
    ]
    assert bank.offers(bank.upload(rows)) == []


# 4. The last day is the closing-balance step's
def test_the_last_day_gets_no_offer(bank: Bank) -> None:
    put_balance(bank.client, bank.id, "2026-03-04", "1.00")
    assert bank.offers(bank.upload()) == []


# 5. Closed months
def test_accepting_in_a_closed_month_asks(bank: Bank) -> None:
    put_balance(bank.client, bank.id, "2026-03-01", "1000.00")
    batch = bank.upload()
    assert bank.client.put("/api/close", json={"through": "2026-03-31"}).status_code == 200
    assert bank.answer(batch, "2026-03-01", accept=True).status_code == 409
    assert bank.balance("2026-03-01") == "1000.00"
    assert bank.answer(batch, "2026-03-01", accept=True, **CONFIRM).status_code == 204
    assert bank.balance("2026-03-01") == "1100.00"


# 6. Declining
def test_declining_changes_nothing_and_an_answer_is_final(bank: Bank) -> None:
    put_balance(bank.client, bank.id, "2026-03-01", "1000.00")
    batch = bank.upload()
    assert bank.answer(batch, "2026-03-01", accept=False).status_code == 204
    assert bank.balance("2026-03-01") == "1000.00"
    assert bank.offers(batch)[0]["status"] == "declined"
    assert bank.answer(batch, "2026-03-01", accept=True).status_code == 422
    assert bank.answer(batch, "2026-03-05", accept=True).status_code == 404


def test_accepting_after_the_balance_changed_is_refused(bank: Bank) -> None:
    put_balance(bank.client, bank.id, "2026-03-01", "1000.00")
    batch = bank.upload()
    put_balance(bank.client, bank.id, "2026-03-01", "999.00")
    assert bank.answer(batch, "2026-03-01", accept=True).status_code == 422
    assert bank.balance("2026-03-01") == "999.00"


# 7. Undo
def test_undo_puts_back_the_recorded_amount(bank: Bank) -> None:
    put_balance(bank.client, bank.id, "2026-03-01", "1000.00")
    batch = bank.upload()
    bank.answer(batch, "2026-03-01", accept=True)
    assert bank.client.delete(f"/api/imports/{batch}").status_code == 204
    assert bank.balance("2026-03-01") == "1000.00"


def test_undo_leaves_a_balance_changed_since(bank: Bank) -> None:
    put_balance(bank.client, bank.id, "2026-03-01", "1000.00")
    batch = bank.upload()
    bank.answer(batch, "2026-03-01", accept=True)
    put_balance(bank.client, bank.id, "2026-03-01", "1111.00")
    assert bank.client.delete(f"/api/imports/{batch}").status_code == 204
    assert bank.balance("2026-03-01") == "1111.00"


def test_undoing_an_accepted_offer_in_a_closed_month_asks(bank: Bank) -> None:
    put_balance(bank.client, bank.id, "2026-03-01", "1000.00")
    batch = bank.upload()
    bank.answer(batch, "2026-03-01", accept=True)
    assert bank.client.put("/api/close", json={"through": "2026-03-31"}).status_code == 200
    assert bank.client.delete(f"/api/imports/{batch}").status_code == 409
    assert bank.client.delete(f"/api/imports/{batch}", params=CONFIRM).status_code == 204


# Backup
def test_offers_survive_a_backup_and_undo_still_puts_back(bank: Bank) -> None:
    put_balance(bank.client, bank.id, "2026-03-01", "1000.00")
    put_balance(bank.client, bank.id, "2026-03-02", "1.00")
    batch = bank.upload()
    bank.answer(batch, "2026-03-01", accept=True)
    before = export(bank.client)
    assert before["imports"][0]["balance_offers"] == [
        {"date": "2026-03-01", "recorded": "1000.00", "file": "1100.00", "status": "accepted"},
        {"date": "2026-03-02", "recorded": "1.00", "file": "1087.50", "status": "open"},
    ]
    assert restore(bank.client, before).status_code == 204
    assert export(bank.client) == before
    restored = bank.client.get("/api/imports").json()[0]["id"]
    assert bank.client.delete(f"/api/imports/{restored}").status_code == 204
    bank.id = bank.client.get("/api/accounts").json()[0]["id"]
    assert bank.balance("2026-03-01") == "1000.00"


def test_a_backup_without_offers_restores_with_none(bank: Bank) -> None:
    bank.upload()
    data = export(bank.client)
    del data["imports"][0]["balance_offers"]
    assert restore(bank.client, data).status_code == 204
    assert export(bank.client)["imports"][0]["balance_offers"] == []
