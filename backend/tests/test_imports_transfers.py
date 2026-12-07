"""Own transfers through the API (#137): suggest, confirm a pair, pairs by hand, undo.

EUR base; two fake accounts, Bank and Savings. Fake data only.
"""

from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from tests.fake_caixabank import movement, xlsx


@pytest.fixture
def api(signed_in: TestClient) -> TestClient:
    assert signed_in.put("/api/base-currency", json={"code": "EUR"}).status_code == 200
    return signed_in


def account(client: TestClient, name: str, currency: str = "EUR") -> int:
    form = {"name": name, "type": "cash", "currency": currency}
    return client.post("/api/accounts", json=form).json()["id"]


class Import:
    """One uploaded file: its batch and its rows, oldest first."""

    def __init__(self, client: TestClient, account_id: int, *rows: list[object]) -> None:
        self.client = client
        url = f"/api/accounts/{account_id}/imports?source=caixabank"
        self.id = client.post(url, content=xlsx(list(rows))).json()["batch"]["id"]

    def rows(self) -> list[dict[str, Any]]:
        return self.client.get(f"/api/imports/{self.id}").json()["rows"]

    def row(self, position: int = 0) -> dict[str, Any]:
        return self.rows()[position]

    def confirm(self, *choices: dict[str, Any]) -> httpx2.Response:
        return self.client.post(f"/api/imports/{self.id}/confirm", json={"rows": choices})

    def pairs(self, position: int = 0) -> httpx2.Response:
        return self.client.get(f"/api/imports/{self.id}/rows/{self.row(position)['id']}/pairs")

    def undo(self) -> None:
        assert self.client.delete(f"/api/imports/{self.id}").status_code == 204


def out(day: str, amount: float, label: str = "TRANSFER TO SAVINGS") -> list[object]:
    return movement(day, value_day=day, expense=amount, balance=1000, label=label)


def into(day: str, amount: float, label: str = "TRANSFER FROM BANK") -> list[object]:
    return movement(day, value_day=day, income=amount, balance=1000, label=label)


def transfer(row: dict[str, Any], to_account_id: int, **pair: int) -> dict[str, Any]:
    return {"row_id": row["id"], "template": "transfer", "to_account_id": to_account_id, **pair}


def entries(client: TestClient) -> list[dict[str, Any]]:
    return client.get("/api/entries").json()["entries"]


def entry(client: TestClient, entry_id: int) -> dict[str, Any]:
    return client.get(f"/api/entries/{entry_id}").json()


def net_worth(client: TestClient, on: str) -> str:
    return client.get("/api/net-worth", params={"on": on}).json()["net_worth"]


class Setup:
    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.bank, self.savings = account(client, "Bank"), account(client, "Savings")
        for account_id in (self.bank, self.savings):
            path = f"/api/accounts/{account_id}/balances/2026-02-28"
            assert client.put(path, json={"amount": "1000.00"}).status_code == 200


@pytest.fixture
def s(api: TestClient) -> Setup:
    return Setup(api)


# 1 and 3. Matched rows get a transfer suggestion with the other leg
def test_two_imported_legs_suggest_each_other(s: Setup) -> None:
    bank = Import(s.client, s.bank, out("04/03/2026", 50))
    savings = Import(s.client, s.savings, into("06/03/2026", 50))
    sent, received = bank.row(), savings.row()
    assert sent["suggestion"] == {
        "template": "transfer",
        "category_id": None,
        "to_account_id": s.savings,
        "source": "transfer_match",
        "rule_id": None,
        "rule_text": None,
        "pair": {
            "row_id": received["id"],
            "entry_id": None,
            "account_id": s.savings,
            "date": "2026-03-06",
            "label": "TRANSFER FROM BANK",
        },
    }
    assert received["suggestion"]["pair"]["row_id"] == sent["id"]
    assert received["suggestion"]["to_account_id"] == s.bank


def test_a_tie_gives_no_suggestion_and_asks_to_choose(s: Setup) -> None:
    third = account(s.client, "Cash")
    bank = Import(s.client, s.bank, out("04/03/2026", 50))
    Import(s.client, s.savings, into("05/03/2026", 50))
    Import(s.client, third, into("05/03/2026", 50))
    assert bank.row()["suggestion"] is None
    assert bank.row()["several_pairs"] is True


# 6. Two rows on the same day make one transfer entry (other days: test_transit.py)
def test_confirming_a_same_day_pair_of_rows_makes_one_transfer(s: Setup) -> None:
    bank = Import(s.client, s.bank, out("04/03/2026", 50))
    savings = Import(s.client, s.savings, into("04/03/2026", 50))
    before = net_worth(s.client, "2026-03-31")
    received = savings.row()
    response = savings.confirm(transfer(received, s.bank, pair_row_id=bank.row()["id"]))
    assert response.status_code == 200
    [made] = entries(s.client)
    assert made["date"] == "2026-03-04"
    assert (made["account_id"], made["to_account_id"], made["amount"]) == (
        s.bank,
        s.savings,
        "50.00",
    )
    assert bank.row()["entry_id"] == savings.row()["entry_id"] == made["id"]
    assert net_worth(s.client, "2026-03-31") == before
    labels = [text["label"] for text in entry(s.client, made["id"])["bank_texts"]]
    assert labels == ["TRANSFER TO SAVINGS", "TRANSFER FROM BANK"]


# 5 and 7. A row matches a transfer already in the journal, and links to it
def hand_made(s: Setup, on: str = "2026-03-04", amount: str = "50.00") -> int:
    form = {
        "template": "transfer",
        "date": on,
        "account_id": s.bank,
        "amount": amount,
        "to_account_id": s.savings,
    }
    response = s.client.post("/api/entries", json=form)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_a_row_matches_and_links_to_a_transfer_entry_without_a_new_one(s: Setup) -> None:
    made = hand_made(s)
    savings = Import(s.client, s.savings, into("05/03/2026", 50))
    received = savings.row()
    assert received["suggestion"]["pair"]["entry_id"] == made
    response = savings.confirm(transfer(received, s.bank, pair_entry_id=made))
    assert response.status_code == 200
    assert [e["id"] for e in entries(s.client)] == [made]
    assert savings.row()["entry_id"] == made


def test_a_side_already_linked_or_an_expense_entry_does_not_match(s: Setup) -> None:
    made = hand_made(s)
    first = Import(s.client, s.savings, into("05/03/2026", 50))
    first.confirm(transfer(first.row(), s.bank, pair_entry_id=made))
    food = s.client.post("/api/categories", json={"name": "Food", "parent_code": "629"})
    expense = {
        "template": "expense",
        "date": "2026-03-04",
        "account_id": s.bank,
        "amount": "50.00",
        "category_id": food.json()["id"],
    }
    assert s.client.post("/api/entries", json=expense).status_code == 201
    second = Import(s.client, s.savings, into("06/03/2026", 50, label="OTHER"))
    assert second.row()["suggestion"] is None
    assert second.pairs().json() == []


# 8. Refused pairs
def test_a_pair_already_taken_in_the_wrong_account_or_amount_is_refused(s: Setup) -> None:
    third = account(s.client, "Cash")
    # Newest first, as the bank exports it; rows come back oldest first.
    bank = Import(s.client, s.bank, out("04/03/2026", 50), out("03/03/2026", 20, label="OTHER"))
    savings = Import(s.client, s.savings, into("05/03/2026", 50))
    received, other, sent = savings.row(), bank.row(0), bank.row(1)
    wrong_amount = transfer(received, s.bank, pair_row_id=other["id"])
    wrong_account = transfer(received, third, pair_row_id=sent["id"])
    not_transfer = {"row_id": received["id"], "template": "income", "pair_row_id": sent["id"]}
    for choice in (wrong_amount, wrong_account, not_transfer):
        assert savings.confirm(choice).status_code == 422
    assert savings.confirm(transfer(received, s.bank, pair_row_id=sent["id"])).status_code == 200
    late = Import(s.client, third, into("05/03/2026", 50, label="LATE"))
    taken = transfer(late.row(), s.bank, pair_row_id=sent["id"])
    assert late.confirm(taken).status_code == 422
    assert len(entries(s.client)) == 1


def test_a_transfer_entry_between_other_accounts_is_refused(s: Setup) -> None:
    made = hand_made(s)
    third = account(s.client, "Cash")
    cash = Import(s.client, third, into("05/03/2026", 50))
    assert cash.confirm(transfer(cash.row(), s.bank, pair_entry_id=made)).status_code == 422


# 9. Undo
def test_undo_deletes_the_entry_its_rows_created(s: Setup) -> None:
    bank = Import(s.client, s.bank, out("04/03/2026", 50))
    bank.confirm(transfer(bank.row(), s.savings))
    bank.undo()
    assert entries(s.client) == []


def test_undo_keeps_a_shared_entry_and_the_other_import_takes_it_over(s: Setup) -> None:
    bank = Import(s.client, s.bank, out("04/03/2026", 50))
    savings = Import(s.client, s.savings, into("05/03/2026", 50))
    bank.confirm(transfer(bank.row(), s.savings, pair_row_id=savings.row()["id"]))
    [made] = entries(s.client)
    bank.undo()
    assert [e["id"] for e in entries(s.client)] == [made["id"]]
    assert savings.row()["entry_id"] == made["id"]
    savings.undo()
    assert entries(s.client) == []


def test_undo_never_deletes_a_hand_made_entry(s: Setup) -> None:
    made = hand_made(s)
    savings = Import(s.client, s.savings, into("05/03/2026", 50))
    savings.confirm(transfer(savings.row(), s.bank, pair_entry_id=made))
    savings.undo()
    assert [e["id"] for e in entries(s.client)] == [made]
    again = Import(s.client, s.savings, into("05/03/2026", 50))
    assert again.row()["suggestion"]["pair"]["entry_id"] == made


# 10. Pairs by hand
def test_pairs_by_hand_list_any_date_in_the_same_currency(s: Setup) -> None:
    dollars = account(s.client, "Dollars", currency="USD")
    bank = Import(s.client, s.bank, out("04/03/2026", 50))
    savings = Import(s.client, s.savings, into("25/03/2026", 50))
    Import(s.client, dollars, movement("05/03/2026", income=50, balance=50, currency="USD"))
    assert bank.row()["suggestion"] is None  # 21 days: too far to suggest
    pairs = bank.pairs()
    assert pairs.status_code == 200
    assert [p["row_id"] for p in pairs.json()] == [savings.row()["id"]]


def test_pairs_of_a_confirmed_row_are_refused(s: Setup) -> None:
    bank = Import(s.client, s.bank, out("04/03/2026", 50))
    bank.confirm(transfer(bank.row(), s.savings))
    assert bank.pairs().status_code == 422


def test_both_rows_of_a_hand_made_transfer_link_to_it_without_a_second_entry(s: Setup) -> None:
    made = hand_made(s, on="2026-03-03")
    bank = Import(s.client, s.bank, out("04/03/2026", 50))
    savings = Import(s.client, s.savings, into("04/03/2026", 50))
    for batch, other in ((bank, s.savings), (savings, s.bank)):
        assert batch.row()["suggestion"]["pair"]["entry_id"] == made
        assert batch.confirm(transfer(batch.row(), other, pair_entry_id=made)).status_code == 200
    assert [e["id"] for e in entries(s.client)] == [made]
    assert bank.row()["entry_id"] == savings.row()["entry_id"] == made
