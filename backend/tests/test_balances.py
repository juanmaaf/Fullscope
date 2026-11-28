import httpx2
from fastapi.testclient import TestClient
from sqlalchemy import select

from fullscope.balances.models import Balance
from fullscope.db import SessionLocal
from fullscope.main import app


def account(client: TestClient, currency: str = "EUR") -> int:
    form = {"name": f"Account {currency}", "type": "cash", "currency": currency}
    return client.post("/api/accounts", json=form).json()["id"]


def put(client: TestClient, account_id: int, on: str, amount: str) -> httpx2.Response:
    return client.put(f"/api/accounts/{account_id}/balances/{on}", json={"amount": amount})


def listed(client: TestClient, account_id: int) -> list[dict[str, str]]:
    return client.get(f"/api/accounts/{account_id}/balances").json()


def test_amount_is_stored_exactly_and_shown_with_the_currency_decimals(
    signed_in: TestClient,
) -> None:
    eur, jpy = account(signed_in, "EUR"), account(signed_in, "JPY")
    assert put(signed_in, eur, "2026-01-31", "1234.5").json() == {
        "date": "2026-01-31",
        "amount": "1234.50",
    }
    assert put(signed_in, jpy, "2026-01-31", "1234").json()["amount"] == "1234"


def test_too_many_decimals_for_the_currency_is_rejected(signed_in: TestClient) -> None:
    jpy = account(signed_in, "JPY")
    assert put(signed_in, jpy, "2026-01-31", "1234.5").status_code == 422
    assert listed(signed_in, jpy) == []


def test_amount_as_a_json_number_is_rejected(signed_in: TestClient) -> None:
    eur = account(signed_in)
    response = signed_in.put(f"/api/accounts/{eur}/balances/2026-01-31", json={"amount": 0.1})
    assert response.status_code == 422


def test_same_date_replaces_the_balance(signed_in: TestClient) -> None:
    eur = account(signed_in)
    put(signed_in, eur, "2026-01-31", "100")
    put(signed_in, eur, "2026-01-31", "200")
    assert listed(signed_in, eur) == [{"date": "2026-01-31", "amount": "200.00"}]


def test_balances_are_listed_newest_first(signed_in: TestClient) -> None:
    eur = account(signed_in)
    put(signed_in, eur, "2026-01-31", "100")
    put(signed_in, eur, "2026-03-31", "300")
    put(signed_in, eur, "2026-02-28", "200")
    assert [b["date"] for b in listed(signed_in, eur)] == ["2026-03-31", "2026-02-28", "2026-01-31"]


def test_impossible_date_is_rejected(signed_in: TestClient) -> None:
    assert put(signed_in, account(signed_in), "2026-02-30", "1").status_code == 422


def test_delete_removes_one_balance(signed_in: TestClient) -> None:
    eur = account(signed_in)
    put(signed_in, eur, "2026-01-31", "100")
    put(signed_in, eur, "2026-02-28", "200")
    assert signed_in.delete(f"/api/accounts/{eur}/balances/2026-01-31").status_code == 204
    assert [b["date"] for b in listed(signed_in, eur)] == ["2026-02-28"]
    assert signed_in.delete(f"/api/accounts/{eur}/balances/2026-01-31").status_code == 404


def test_unknown_account_is_404(signed_in: TestClient) -> None:
    assert signed_in.get("/api/accounts/999/balances").status_code == 404
    assert put(signed_in, 999, "2026-01-31", "1").status_code == 404
    assert signed_in.delete("/api/accounts/999/balances/2026-01-31").status_code == 404


def test_deleting_an_account_deletes_its_balances(signed_in: TestClient) -> None:
    first, second = account(signed_in, "EUR"), account(signed_in, "USD")
    put(signed_in, first, "2026-01-31", "100")
    put(signed_in, second, "2026-01-31", "100")
    signed_in.delete(f"/api/accounts/{first}")
    with SessionLocal() as db:
        left = db.scalars(select(Balance.account_id)).all()
    assert left == [second]


def test_balances_need_a_session() -> None:
    assert TestClient(app).get("/api/accounts/1/balances").status_code == 401
