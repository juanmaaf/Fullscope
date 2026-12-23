"""Uploading a bank file into a batch of staged rows (#134). Fake files only."""

from typing import Any

import httpx2
from fastapi.testclient import TestClient

from fullscope.imports.routes import MAX_FILE_BYTES
from fullscope.main import app
from tests.fake_caixabank import movement, xlsx
from tests.fake_inversis import html
from tests.fake_inversis import movement as inversis_movement
from tests.fake_revolut import csv as revolut_csv
from tests.fake_revolut import movement as revolut_movement

# Newest first, as the bank exports it: 100 in, then 10 and 20 out.
MARCH = [
    movement("03/03/2026", expense=20, balance=70, label="SHOP C"),
    movement("02/03/2026", expense=10, balance=90, label="SHOP B"),
    movement("01/03/2026", income=100, balance=100, label="SALARY A"),
]


def account(client: TestClient, currency: str = "EUR", name: str = "Bank") -> int:
    form = {"name": name, "type": "cash", "currency": currency}
    return client.post("/api/accounts", json=form).json()["id"]


def upload(client: TestClient, account_id: int, rows: list[list[object]]) -> httpx2.Response:
    return send(client, account_id, xlsx(rows))


def send(client: TestClient, account_id: int, data: bytes) -> httpx2.Response:
    url = f"/api/accounts/{account_id}/imports?source=caixabank"
    return client.post(url, content=data, headers={"Content-Type": "application/octet-stream"})


def detail(client: TestClient, batch_id: int) -> dict[str, Any]:
    return client.get(f"/api/imports/{batch_id}").json()


def test_an_upload_stages_every_row_oldest_first(signed_in: TestClient) -> None:
    bank = account(signed_in)
    response = upload(signed_in, bank, MARCH)
    assert response.status_code == 201
    body = response.json()
    assert {k: body[k] for k in ("new", "already_imported", "conflicts")} == {
        "new": 3,
        "already_imported": 0,
        "conflicts": 0,
    }
    batch = body["batch"]
    assert (batch["account_id"], batch["currency"], batch["source"]) == (bank, "EUR", "caixabank")
    assert (batch["first_date"], batch["last_date"]) == ("2026-03-01", "2026-03-03")
    assert batch["balance_misses"] == []

    rows = detail(signed_in, batch["id"])["rows"]
    assert [(r["date"], r["label"], r["amount"], r["balance"]) for r in rows] == [
        ("2026-03-01", "SALARY A", "100.00", "100.00"),
        ("2026-03-02", "SHOP B", "-10.00", "90.00"),
        ("2026-03-03", "SHOP C", "-20.00", "70.00"),
    ]
    assert [b["id"] for b in signed_in.get("/api/imports").json()] == [batch["id"]]


# 3. Currency
def test_a_file_in_another_currency_is_refused(signed_in: TestClient) -> None:
    response = upload(signed_in, account(signed_in, "USD"), MARCH)
    assert response.status_code == 422
    assert response.json()["detail"] == "The file is in EUR, the account in USD."
    assert signed_in.get("/api/imports").json() == []


def test_a_file_whose_currency_is_not_a_code_is_refused_without_echoing_it(
    signed_in: TestClient,
) -> None:
    rows = [movement(currency="SECRET TEXT")]
    detail_text = upload(signed_in, account(signed_in), rows).json()["detail"]
    assert "SECRET" not in detail_text


# 6. A miss is shown on the batch
def test_a_day_that_misses_the_running_balance_is_shown(signed_in: TestClient) -> None:
    rows = [
        movement("03/03/2026", expense=20, balance=75),  # adds up from day 2's 95
        movement("02/03/2026", expense=10, balance=95),  # 100 - 10 is not 95
        MARCH[2],
    ]
    batch = upload(signed_in, account(signed_in), rows).json()["batch"]
    assert batch["balance_misses"] == ["2026-03-02"]


# 8-12. Identity
def test_the_same_file_twice_adds_nothing(signed_in: TestClient) -> None:
    bank = account(signed_in)
    upload(signed_in, bank, MARCH)
    body = upload(signed_in, bank, MARCH).json()
    assert body == {"batch": None, "new": 0, "already_imported": 3, "conflicts": 0, "changed": []}
    assert len(signed_in.get("/api/imports").json()) == 1


def test_an_overlapping_file_stages_only_the_new_rows(signed_in: TestClient) -> None:
    bank = account(signed_in)
    upload(signed_in, bank, MARCH)
    later = [movement("04/03/2026", expense=5, balance=65, label="SHOP D"), MARCH[0]]
    body = upload(signed_in, bank, later).json()
    assert (body["new"], body["already_imported"]) == (1, 1)
    assert [r["label"] for r in detail(signed_in, body["batch"]["id"])["rows"]] == ["SHOP D"]
    assert body["batch"]["first_date"] == "2026-03-03"  # the file's period


def test_identical_rows_in_one_file_are_both_staged_once(signed_in: TestClient) -> None:
    bank = account(signed_in)
    twins = [movement(expense=10, balance=80), movement(expense=10, balance=80)]
    assert upload(signed_in, bank, twins).json()["new"] == 2
    assert upload(signed_in, bank, twins).json()["new"] == 0


def test_the_same_file_in_two_accounts_is_staged_in_both(signed_in: TestClient) -> None:
    first, second = account(signed_in, name="One"), account(signed_in, name="Two")
    assert upload(signed_in, first, MARCH).json()["new"] == 3
    assert upload(signed_in, second, MARCH).json()["new"] == 3


def test_a_near_match_is_staged_as_a_conflict(signed_in: TestClient) -> None:
    bank = account(signed_in)
    first = upload(signed_in, bank, MARCH).json()["batch"]["id"]
    shop_c = detail(signed_in, first)["rows"][2]
    changed = movement("03/03/2026", expense=20, balance=70, label="SHOP C", extra=("NEW",))
    body = upload(signed_in, bank, [changed]).json()
    assert (body["new"], body["conflicts"]) == (1, 1)
    [row] = detail(signed_in, body["batch"]["id"])["rows"]
    assert row["conflict_with_id"] == shop_c["id"]
    assert row["extra"] == "NEW"


def test_a_second_identical_purchase_in_a_later_file_is_no_conflict(
    signed_in: TestClient,
) -> None:
    bank = account(signed_in)
    one = movement("05/03/2026", expense=2, balance=98, label="BAR")
    upload(signed_in, bank, [one])
    two = movement("05/03/2026", expense=2, balance=96, label="BAR")
    body = upload(signed_in, bank, [two, one]).json()
    assert (body["new"], body["already_imported"], body["conflicts"]) == (1, 1, 0)


def test_a_near_match_in_another_account_is_no_conflict(signed_in: TestClient) -> None:
    upload(signed_in, account(signed_in, name="One"), MARCH)
    changed = movement("03/03/2026", expense=20, balance=70, label="SHOP C", extra=("NEW",))
    assert upload(signed_in, account(signed_in, name="Two"), [changed]).json()["conflicts"] == 0


def test_deleting_the_account_deletes_its_batches(signed_in: TestClient) -> None:
    bank = account(signed_in)
    upload(signed_in, bank, MARCH)
    assert signed_in.delete(f"/api/accounts/{bank}").status_code == 204
    assert signed_in.get("/api/imports").json() == []


# 13. Errors
def test_an_unknown_account_or_batch_is_404(signed_in: TestClient) -> None:
    assert upload(signed_in, 999, MARCH).status_code == 404
    assert signed_in.get("/api/imports/999").status_code == 404


def test_a_body_over_5_mb_is_413(signed_in: TestClient) -> None:
    assert send(signed_in, account(signed_in), b"0" * (MAX_FILE_BYTES + 1)).status_code == 413


def test_a_bad_file_is_422_naming_only_row_and_column(signed_in: TestClient) -> None:
    bank = account(signed_in)
    response = upload(signed_in, bank, [movement(expense="SECRET 12,50")])
    assert response.status_code == 422
    assert response.json()["detail"] == "Row 4, column Gasto (-): expected a number"
    assert send(signed_in, bank, b"not a spreadsheet").status_code == 422


def test_an_unknown_source_is_422(signed_in: TestClient) -> None:
    url = f"/api/accounts/{account(signed_in)}/imports?source=otherbank"
    assert signed_in.post(url, content=xlsx(MARCH)).status_code == 422


def test_imports_need_a_session() -> None:
    client = TestClient(app)
    assert client.get("/api/imports").status_code == 401
    assert send(client, 1, xlsx(MARCH)).status_code == 401


# Inversis (#178)
INVERSIS_MARCH = html(
    [
        inversis_movement(
            "02/03/2026", kind="TRANSFERENCIA FALSA", amount="+50,00", balance="150,00"
        ),
        inversis_movement("03/03/2026", kind="SUSCRIPCION IIC", amount="-30,00", balance="120,00"),
    ]
)


def send_inversis(client: TestClient, account_id: int) -> httpx2.Response:
    url = f"/api/accounts/{account_id}/imports?source=inversis"
    return client.post(url, content=INVERSIS_MARCH)


def test_an_inversis_file_stages_in_the_account_currency(signed_in: TestClient) -> None:
    cash = account(signed_in)
    response = send_inversis(signed_in, cash)
    assert response.status_code == 201
    batch = response.json()["batch"]
    assert (batch["currency"], batch["source"], batch["balance_misses"]) == ("EUR", "inversis", [])
    rows = detail(signed_in, batch["id"])["rows"]
    assert [(r["date"], r["label"], r["amount"], r["balance"]) for r in rows] == [
        ("2026-03-02", "TRANSFERENCIA FALSA", "50.00", "150.00"),
        ("2026-03-03", "SUSCRIPCION IIC", "-30.00", "120.00"),
    ]


def test_the_same_inversis_file_twice_adds_nothing(signed_in: TestClient) -> None:
    cash = account(signed_in)
    send_inversis(signed_in, cash)
    body = send_inversis(signed_in, cash).json()
    assert body == {"batch": None, "new": 0, "already_imported": 2, "conflicts": 0, "changed": []}


def test_an_inversis_file_sent_as_caixabank_is_422(signed_in: TestClient) -> None:
    assert send(signed_in, account(signed_in), INVERSIS_MARCH).status_code == 422


# Revolut (#179)
REVOLUT_MARCH = revolut_csv(
    [
        revolut_movement(
            "2026-03-02 9:00:00", kind="TOPUP", description="Top-up", amount="100", balance="100"
        ),
        revolut_movement(
            "2026-03-03 18:30:00",
            kind="ATM",
            description="Fake ATM",
            amount="-50.00",
            fee="1.50",
            balance="48.50",
        ),
    ]
)


def send_revolut(client: TestClient, account_id: int) -> httpx2.Response:
    url = f"/api/accounts/{account_id}/imports?source=revolut"
    return client.post(url, content=REVOLUT_MARCH)


def test_a_revolut_fee_stages_as_its_own_row(signed_in: TestClient) -> None:
    response = send_revolut(signed_in, account(signed_in))
    assert response.status_code == 201
    batch = response.json()["batch"]
    assert (batch["source"], batch["balance_misses"]) == ("revolut", [])
    rows = detail(signed_in, batch["id"])["rows"]
    assert [(r["date"], r["label"], r["amount"], r["balance"]) for r in rows] == [
        ("2026-03-02", "Top-up", "100.00", "100.00"),
        ("2026-03-03", "Fake ATM", "-50.00", "50.00"),
        ("2026-03-03", "Fee", "-1.50", "48.50"),
    ]


def test_the_same_revolut_file_twice_adds_nothing(signed_in: TestClient) -> None:
    wallet = account(signed_in)
    send_revolut(signed_in, wallet)
    body = send_revolut(signed_in, wallet).json()
    assert body == {"batch": None, "new": 0, "already_imported": 3, "conflicts": 0, "changed": []}


def test_a_revolut_top_up_matches_a_bank_outflow_as_an_own_transfer(
    signed_in: TestClient,
) -> None:
    bank, revolut = account(signed_in, name="Bank"), account(signed_in, name="Revolut")
    upload(signed_in, bank, [movement("01/03/2026", expense=100, balance=900, label="TO REVOLUT")])
    top_up = detail(signed_in, send_revolut(signed_in, revolut).json()["batch"]["id"])["rows"][0]
    suggestion = top_up["suggestion"]
    assert (suggestion["source"], suggestion["to_account_id"]) == ("transfer_match", bank)
