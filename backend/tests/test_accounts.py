from datetime import UTC, datetime, timedelta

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
    assert signed_in.get("/api/accounts").json() == [created.json() | {"latest_balance": None}]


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


# Latest balance in the list (#51): the net worth rule, latest on or before `on`.


def record(client: TestClient, account_id: int, on: str, amount: str) -> None:
    path = f"/api/accounts/{account_id}/balances/{on}"
    assert client.put(path, json={"amount": amount}).status_code == 200


def latest(client: TestClient, on: str | None = "2026-03-31") -> dict[str, object] | None:
    query = "" if on is None else f"?on={on}"
    return client.get(f"/api/accounts{query}").json()[0]["latest_balance"]


def test_no_balances_means_no_latest_balance(signed_in: TestClient) -> None:
    create(signed_in)
    assert latest(signed_in) is None


def test_balance_on_the_date_counts(signed_in: TestClient) -> None:
    record(signed_in, create(signed_in).json()["id"], "2026-03-31", "100")
    assert latest(signed_in) == {"date": "2026-03-31", "amount": "100.00"}


def test_balance_the_day_after_does_not_count(signed_in: TestClient) -> None:
    record(signed_in, create(signed_in).json()["id"], "2026-04-01", "100")
    assert latest(signed_in) is None


def test_newest_of_several_earlier_balances(signed_in: TestClient) -> None:
    account_id = create(signed_in).json()["id"]
    record(signed_in, account_id, "2026-01-31", "900")
    record(signed_in, account_id, "2026-02-28", "1234.56")
    record(signed_in, account_id, "2025-12-31", "800")
    assert latest(signed_in) == {"date": "2026-02-28", "amount": "1234.56"}


def test_newest_on_or_before_ignores_later_balances(signed_in: TestClient) -> None:
    account_id = create(signed_in).json()["id"]
    record(signed_in, account_id, "2026-02-28", "500")
    record(signed_in, account_id, "2026-04-30", "700")
    assert latest(signed_in) == {"date": "2026-02-28", "amount": "500.00"}


@pytest.mark.parametrize(("currency", "amount"), [("JPY", "1500"), ("KWD", "1.234")])
def test_amount_keeps_the_currency_decimals(
    signed_in: TestClient, currency: str, amount: str
) -> None:
    record(signed_in, create(signed_in, currency=currency).json()["id"], "2026-03-01", amount)
    assert latest(signed_in) == {"date": "2026-03-01", "amount": amount}


def test_without_a_date_today_in_utc_is_used(signed_in: TestClient) -> None:
    account_id = create(signed_in).json()["id"]
    today = datetime.now(UTC).date()
    record(signed_in, account_id, today.isoformat(), "10")
    record(signed_in, account_id, (today + timedelta(days=1)).isoformat(), "20")
    assert latest(signed_in, on=None) == {"date": today.isoformat(), "amount": "10.00"}


def test_each_account_gets_its_own_latest_balance(signed_in: TestClient) -> None:
    savings = create(signed_in, name="Savings").json()["id"]
    loan = create(signed_in, name="Loan", account_type="loan").json()["id"]
    record(signed_in, savings, "2026-03-01", "100")
    record(signed_in, loan, "2026-02-01", "50")
    accounts = signed_in.get("/api/accounts?on=2026-03-31").json()
    listed = {a["name"]: a["latest_balance"] for a in accounts}
    assert listed == {
        "Loan": {"date": "2026-02-01", "amount": "50.00"},
        "Savings": {"date": "2026-03-01", "amount": "100.00"},
    }


def test_a_funds_isin_and_units_are_kept_changed_and_cleared(signed_in: TestClient) -> None:
    form = {"name": "World fund", "type": "investment", "currency": "EUR"}
    reference = {"isin": " ie00b0000001 ", "units": "12.345678"}
    fund = signed_in.post("/api/accounts", json=form | reference).json()
    assert (fund["isin"], fund["units"]) == ("IE00B0000001", "12.345678")
    path = f"/api/accounts/{fund['id']}"
    renamed = signed_in.patch(path, json={"name": "World"}).json()
    assert (renamed["isin"], renamed["units"]) == ("IE00B0000001", "12.345678")
    changed = signed_in.patch(path, json={"isin": "", "units": "20"}).json()
    assert (changed["isin"], changed["units"]) == (None, "20")


@pytest.mark.parametrize(
    "bad", [{"isin": "IE00B000001"}, {"isin": "1E00B0000001"}, {"units": "-1"}, {"units": "1,5"}]
)
def test_a_bad_isin_or_units_is_rejected(signed_in: TestClient, bad: dict[str, str]) -> None:
    form = {"name": "World fund", "type": "investment", "currency": "EUR"}
    assert signed_in.post("/api/accounts", json=form | bad).status_code == 422
    account_id = signed_in.post("/api/accounts", json=form).json()["id"]
    assert signed_in.patch(f"/api/accounts/{account_id}", json=bad).status_code == 422
