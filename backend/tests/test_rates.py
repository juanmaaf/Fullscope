import httpx2
import pytest
from fastapi.testclient import TestClient

from fullscope.main import app
from fullscope.rates.core import InvalidRate, check_rate


@pytest.mark.parametrize("text", ["1.0835", "0.000123", "1", "000.5", "1.10"])
def test_valid_rate_is_kept_exactly(text: str) -> None:
    assert check_rate(text) == text


@pytest.mark.parametrize(
    "text", ["0", "0.0", "00.000", "-1", "1e2", "1,5", "abc", "", ".5", "5.", " 1", "١", "1" * 41]
)
def test_invalid_rate_is_rejected(text: str) -> None:
    with pytest.raises(InvalidRate):
        check_rate(text)


def set_base(client: TestClient, code: str = "EUR") -> httpx2.Response:
    return client.put("/api/base-currency", json={"code": code})


def put_rate(client: TestClient, currency: str, on: str, rate: object) -> httpx2.Response:
    return client.put(f"/api/rates/{currency}/{on}", json={"rate": rate})


def test_base_currency_is_unset_until_chosen(signed_in: TestClient) -> None:
    assert signed_in.get("/api/base-currency").json() == {"code": None}
    assert set_base(signed_in, "eur").json() == {"code": "EUR"}
    assert signed_in.get("/api/base-currency").json() == {"code": "EUR"}


def test_base_currency_is_set_once(signed_in: TestClient) -> None:
    set_base(signed_in, "EUR")
    assert set_base(signed_in, "USD").status_code == 409
    assert signed_in.get("/api/base-currency").json() == {"code": "EUR"}


@pytest.mark.parametrize("code", ["XYZ", ""])
def test_unknown_base_currency_is_rejected(signed_in: TestClient, code: str) -> None:
    assert set_base(signed_in, code).status_code == 422


def test_rate_needs_the_base_currency_first(signed_in: TestClient) -> None:
    assert put_rate(signed_in, "USD", "2026-01-31", "0.92").status_code == 409


def test_rate_is_returned_exactly(signed_in: TestClient) -> None:
    set_base(signed_in)
    body = put_rate(signed_in, "usd", "2026-01-31", "0.000123").json()
    assert body == {"currency": "USD", "date": "2026-01-31", "rate": "0.000123"}


def test_rate_as_a_json_number_is_rejected(signed_in: TestClient) -> None:
    set_base(signed_in)
    assert put_rate(signed_in, "USD", "2026-01-31", 0.92).status_code == 422


@pytest.mark.parametrize(("currency", "rate"), [("EUR", "1"), ("XYZ", "1"), ("USD", "0")])
def test_bad_rate_is_rejected(signed_in: TestClient, currency: str, rate: str) -> None:
    set_base(signed_in)
    assert put_rate(signed_in, currency, "2026-01-31", rate).status_code == 422
    assert signed_in.get("/api/rates").json() == []


def test_same_currency_and_date_replaces_the_rate(signed_in: TestClient) -> None:
    set_base(signed_in)
    put_rate(signed_in, "USD", "2026-01-31", "0.92")
    put_rate(signed_in, "USD", "2026-01-31", "0.93")
    assert [r["rate"] for r in signed_in.get("/api/rates").json()] == ["0.93"]


def test_rates_are_listed_by_currency_newest_first(signed_in: TestClient) -> None:
    set_base(signed_in)
    put_rate(signed_in, "USD", "2026-01-31", "0.92")
    put_rate(signed_in, "GBP", "2026-01-31", "1.17")
    put_rate(signed_in, "USD", "2026-02-28", "0.91")
    listed = [(r["currency"], r["date"]) for r in signed_in.get("/api/rates").json()]
    assert listed == [("GBP", "2026-01-31"), ("USD", "2026-02-28"), ("USD", "2026-01-31")]


def test_delete_removes_one_rate(signed_in: TestClient) -> None:
    set_base(signed_in)
    put_rate(signed_in, "USD", "2026-01-31", "0.92")
    assert signed_in.delete("/api/rates/usd/2026-01-31").status_code == 204
    assert signed_in.get("/api/rates").json() == []
    assert signed_in.delete("/api/rates/USD/2026-01-31").status_code == 404


def test_rates_need_a_session() -> None:
    client = TestClient(app)
    assert client.get("/api/base-currency").status_code == 401
    assert set_base(client).status_code == 401
    assert client.get("/api/rates").status_code == 401
    assert put_rate(client, "USD", "2026-01-31", "0.92").status_code == 401
    assert client.delete("/api/rates/USD/2026-01-31").status_code == 401
