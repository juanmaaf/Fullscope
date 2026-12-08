from fastapi.testclient import TestClient

from fullscope.main import app


def add_account(client: TestClient, name: str, account_type: str, currency: str) -> int:
    form = {"name": name, "type": account_type, "currency": currency}
    return client.post("/api/accounts", json=form).json()["id"]


def put(client: TestClient, path: str, body: dict[str, str]) -> None:
    assert client.put(path, json=body).status_code == 200


def test_needs_the_base_currency(signed_in: TestClient) -> None:
    assert signed_in.get("/api/net-worth").status_code == 409
    assert signed_in.get("/api/net-worth/history").status_code == 409


def test_net_worth_is_traceable_to_its_records(signed_in: TestClient) -> None:
    signed_in.put("/api/base-currency", json={"code": "EUR"})
    cash = add_account(signed_in, "Cash", "cash", "EUR")
    brokerage = add_account(signed_in, "Brokerage", "investment", "USD")
    loan = add_account(signed_in, "Car loan", "loan", "EUR")
    put(signed_in, f"/api/accounts/{cash}/balances/2026-01-31", {"amount": "1000"})
    put(signed_in, f"/api/accounts/{brokerage}/balances/2026-01-15", {"amount": "500.00"})
    put(signed_in, f"/api/accounts/{loan}/balances/2026-01-31", {"amount": "300"})
    put(signed_in, "/api/rates/USD/2026-01-01", {"rate": "0.92"})

    body = signed_in.get("/api/net-worth", params={"on": "2026-01-31"}).json()
    assert (body["net_worth"], body["assets"], body["liabilities"]) == (
        "1160.00",
        "1460.00",
        "300.00",
    )
    assert body["incomplete"] == []
    assert {
        "name": "Brokerage",
        "kind": "asset",
        "currency": "USD",
        "balance_date": "2026-01-15",
        "balance": "500.00",
        "rate": "0.92",
        "rate_date": "2026-01-01",
        "value": "460.00",
    }.items() <= next(line for line in body["lines"] if line["account_id"] == brokerage).items()


def test_missing_rate_is_reported(signed_in: TestClient) -> None:
    signed_in.put("/api/base-currency", json={"code": "EUR"})
    usd = add_account(signed_in, "Brokerage", "investment", "USD")
    put(signed_in, f"/api/accounts/{usd}/balances/2026-01-15", {"amount": "500"})
    body = signed_in.get("/api/net-worth", params={"on": "2026-01-31"}).json()
    assert (body["net_worth"], body["incomplete"], body["lines"][0]["value"]) == (
        "0.00",
        ["USD"],
        None,
    )


def test_history_lists_each_change(signed_in: TestClient) -> None:
    signed_in.put("/api/base-currency", json={"code": "EUR"})
    cash = add_account(signed_in, "Cash", "cash", "EUR")
    put(signed_in, f"/api/accounts/{cash}/balances/2026-01-31", {"amount": "1000"})
    put(signed_in, f"/api/accounts/{cash}/balances/2026-02-28", {"amount": "1200"})
    savings = add_account(signed_in, "Savings", "cash", "EUR")
    put(signed_in, f"/api/accounts/{savings}/balances/2026-03-05", {"amount": "10"})
    points = signed_in.get("/api/net-worth/history", params={"until": "2026-03-10"}).json()
    assert points == [
        {"date": "2026-01-31", "net_worth": "1000.00", "incomplete": False, "started": []},
        {"date": "2026-02-28", "net_worth": "1200.00", "incomplete": False, "started": []},
        {"date": "2026-03-05", "net_worth": "1210.00", "incomplete": False, "started": ["Savings"]},
        {"date": "2026-03-10", "net_worth": "1210.00", "incomplete": False, "started": []},
    ]


def test_allocation_by_type(signed_in: TestClient) -> None:
    assert signed_in.get("/api/allocation").status_code == 409
    signed_in.put("/api/base-currency", json={"code": "EUR"})
    cash = add_account(signed_in, "Cash", "cash", "EUR")
    home = add_account(signed_in, "Home loan", "mortgage", "EUR")
    put(signed_in, f"/api/accounts/{cash}/balances/2026-01-31", {"amount": "600"})
    put(signed_in, f"/api/accounts/{home}/balances/2026-01-31", {"amount": "300"})
    body = signed_in.get("/api/allocation", params={"on": "2026-01-31"}).json()
    assert body == {
        "date": "2026-01-31",
        "currency": "EUR",
        "incomplete": [],
        "assets": [{"type": "cash", "value": "600.00", "share": "100.0", "accounts": ["Cash"]}],
        "liabilities": [
            {"type": "mortgage", "value": "300.00", "share": "100.0", "accounts": ["Home loan"]}
        ],
    }


def test_net_worth_needs_a_session() -> None:
    client = TestClient(app)
    assert client.get("/api/net-worth").status_code == 401
    assert client.get("/api/net-worth/history").status_code == 401
    assert client.get("/api/allocation").status_code == 401
