import httpx2
import pytest
from fastapi.testclient import TestClient

from fullscope.accounts.core import AccountType
from fullscope.main import app

LIABILITIES = {"loan", "mortgage", "credit_card", "other_liability"}


def create(
    client: TestClient, name: str = "Savings", account_type: str = "cash", currency: str = "EUR"
) -> httpx2.Response:
    form = {"name": name, "type": account_type, "currency": currency}
    return client.post("/api/accounts", json=form)


@pytest.mark.parametrize("account_type", list(AccountType))
def test_type_decides_the_kind(signed_in: TestClient, account_type: AccountType) -> None:
    body = create(signed_in, account_type=account_type).json()
    assert body["kind"] == ("liability" if account_type in LIABILITIES else "asset")


def test_created_account_is_listed(signed_in: TestClient) -> None:
    created = create(signed_in)
    assert created.status_code == 201
    assert signed_in.get("/api/accounts").json() == [created.json()]


def test_currency_is_stored_upper_case(signed_in: TestClient) -> None:
    assert create(signed_in, currency="eur").json()["currency"] == "EUR"


@pytest.mark.parametrize("currency", ["XYZ", "EURO", "", "XAU"])
def test_unknown_currency_is_rejected(signed_in: TestClient, currency: str) -> None:
    assert create(signed_in, currency=currency).status_code == 422


def test_unknown_type_is_rejected(signed_in: TestClient) -> None:
    assert create(signed_in, account_type="crypto").status_code == 422


@pytest.mark.parametrize("name", ["", "   ", "x" * 101])
def test_bad_name_is_rejected(signed_in: TestClient, name: str) -> None:
    assert create(signed_in, name=name).status_code == 422


def test_name_is_trimmed(signed_in: TestClient) -> None:
    assert create(signed_in, name="  Savings ").json()["name"] == "Savings"


def test_duplicate_name_ignoring_case_is_rejected(signed_in: TestClient) -> None:
    create(signed_in, name="Savings")
    assert create(signed_in, name="savings").status_code == 409


def test_duplicate_name_ignoring_case_in_any_alphabet_is_rejected(signed_in: TestClient) -> None:
    create(signed_in, name="Épargne")
    assert create(signed_in, name="épargne").status_code == 409
    assert create(signed_in, name="ÉPARGNE").status_code == 409


def test_name_and_type_can_change(signed_in: TestClient) -> None:
    account_id = create(signed_in).json()["id"]
    change = {"name": "Home", "type": "property"}
    body = signed_in.patch(f"/api/accounts/{account_id}", json=change).json()
    assert (body["name"], body["type"], body["kind"]) == ("Home", "property", "asset")


def test_renaming_to_its_own_name_in_another_case_works(signed_in: TestClient) -> None:
    account_id = create(signed_in, name="Savings").json()["id"]
    response = signed_in.patch(f"/api/accounts/{account_id}", json={"name": "SAVINGS"})
    assert response.status_code == 200


def test_renaming_to_another_accounts_name_is_rejected(signed_in: TestClient) -> None:
    create(signed_in, name="Savings")
    account_id = create(signed_in, name="Current").json()["id"]
    response = signed_in.patch(f"/api/accounts/{account_id}", json={"name": "savings"})
    assert response.status_code == 409


def test_with_balances_the_type_keeps_its_kind(signed_in: TestClient) -> None:
    account_id = create(signed_in, account_type="cash").json()["id"]
    signed_in.put(f"/api/accounts/{account_id}/balances/2026-01-31", json={"amount": "1000"})
    path = f"/api/accounts/{account_id}"
    assert signed_in.patch(path, json={"type": "loan"}).status_code == 422
    assert signed_in.patch(path, json={"type": "investment"}).status_code == 200
    assert signed_in.get("/api/accounts").json()[0]["kind"] == "asset"


def test_without_balances_the_type_can_change_kind(signed_in: TestClient) -> None:
    account_id = create(signed_in, account_type="cash").json()["id"]
    body = signed_in.patch(f"/api/accounts/{account_id}", json={"type": "loan"}).json()
    assert body["kind"] == "liability"


def test_currency_cannot_change(signed_in: TestClient) -> None:
    account_id = create(signed_in).json()["id"]
    response = signed_in.patch(f"/api/accounts/{account_id}", json={"currency": "USD"})
    assert response.status_code == 422
    assert signed_in.get("/api/accounts").json()[0]["currency"] == "EUR"


def test_delete_removes_the_account(signed_in: TestClient) -> None:
    account_id = create(signed_in).json()["id"]
    assert signed_in.delete(f"/api/accounts/{account_id}").status_code == 204
    assert signed_in.get("/api/accounts").json() == []


def test_unknown_account_is_404(signed_in: TestClient) -> None:
    assert signed_in.delete("/api/accounts/999").status_code == 404
    assert signed_in.patch("/api/accounts/999", json={"name": "x"}).status_code == 404


def test_accounts_need_a_session() -> None:
    assert TestClient(app).get("/api/accounts").status_code == 401
