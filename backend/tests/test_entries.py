"""Manual entry by template (#119). EUR base; amounts as the API takes them."""

from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fullscope.categories.models import Category
from fullscope.db import SessionLocal
from fullscope.entries.core import AccountRef, Form, Template, form_of, postings_for


@pytest.fixture
def api(signed_in: TestClient) -> TestClient:
    assert signed_in.put("/api/base-currency", json={"code": "EUR"}).status_code == 200
    return signed_in


def account(
    client: TestClient, name: str, account_type: str = "cash", currency: str = "EUR"
) -> int:
    form = {"name": name, "type": account_type, "currency": currency}
    return client.post("/api/accounts", json=form).json()["id"]


def balance(client: TestClient, account_id: int, on: str, amount: str) -> None:
    path = f"/api/accounts/{account_id}/balances/{on}"
    assert client.put(path, json={"amount": amount}).status_code == 200


def category(client: TestClient, name: str, parent_code: str) -> int:
    response = client.post("/api/categories", json={"name": name, "parent_code": parent_code})
    return response.json()["id"]


def net_worth(client: TestClient, on: str) -> str:
    return client.get("/api/net-worth", params={"on": on}).json()["net_worth"]


def create(client: TestClient, **form: Any) -> Any:
    return client.post("/api/entries", json={"date": "2026-03-05", **form})


def postings(response: Any) -> set[tuple[Any, ...]]:
    return {
        (p["account_id"], p["system_code"], p["category_id"], p["currency"], p["amount"])
        for p in response.json()["postings"]
    }


def test_an_expense_lowers_net_worth_from_its_date(api: TestClient) -> None:
    bank, groceries = account(api, "Bank"), category(api, "Food", "602")
    balance(api, bank, "2026-03-01", "1000.00")
    response = create(
        api, template="expense", account_id=bank, category_id=groceries, amount="12.34"
    )
    assert response.status_code == 201
    assert postings(response) == {
        (None, None, groceries, "EUR", "12.34"),
        (bank, None, None, "EUR", "-12.34"),
    }
    assert net_worth(api, "2026-03-04") == "1000.00"
    assert net_worth(api, "2026-03-05") == "987.66"


def test_a_card_expense_raises_what_is_owed(api: TestClient) -> None:
    card, food = account(api, "Card", "credit_card"), category(api, "Food", "602")
    balance(api, card, "2026-03-01", "300.00")
    create(api, template="expense", account_id=card, category_id=food, amount="45.00")
    body = api.get("/api/net-worth", params={"on": "2026-03-05"}).json()
    assert (body["liabilities"], body["net_worth"]) == ("345.00", "-345.00")


def test_income_raises_net_worth(api: TestClient) -> None:
    bank, salary = account(api, "Bank"), category(api, "Job", "705")
    response = create(api, template="income", account_id=bank, category_id=salary, amount="2000")
    assert postings(response) == {
        (bank, None, None, "EUR", "2000.00"),
        (None, None, salary, "EUR", "-2000.00"),
    }
    assert net_worth(api, "2026-03-05") == "2000.00"


def test_a_refund_credits_the_expense_category(api: TestClient) -> None:
    bank, food = account(api, "Bank"), category(api, "Food", "602")
    response = create(api, template="refund", account_id=bank, category_id=food, amount="10.00")
    assert postings(response) == {
        (bank, None, None, "EUR", "10.00"),
        (None, None, food, "EUR", "-10.00"),
    }


def test_a_transfer_between_own_accounts_leaves_net_worth_unchanged(api: TestClient) -> None:
    bank, savings = account(api, "Bank"), account(api, "Savings")
    balance(api, bank, "2026-03-01", "1000.00")
    response = create(
        api, template="transfer", account_id=bank, to_account_id=savings, amount="500"
    )
    assert postings(response) == {
        (bank, None, None, "EUR", "-500.00"),
        (savings, None, None, "EUR", "500.00"),
    }
    for day in ["2026-03-04", "2026-03-05", "2026-03-31"]:
        assert net_worth(api, day) == "1000.00"


def test_a_transfer_across_currencies_posts_to_the_exchange_accounts(api: TestClient) -> None:
    bank, usd = account(api, "Bank"), account(api, "Dollars", currency="USD")
    form = {"template": "transfer", "account_id": bank, "to_account_id": usd, "amount": "900"}
    assert create(api, **form).status_code == 422  # the USD amount is missing
    response = create(api, **form, to_amount="1000")
    assert postings(response) == {
        (bank, None, None, "EUR", "-900.00"),
        (None, "135.EUR", None, "EUR", "900.00"),
        (usd, None, None, "USD", "1000.00"),
        (None, "135.USD", None, "USD", "-1000.00"),
    }


def test_paying_the_card_clears_what_is_owed(api: TestClient) -> None:
    bank, card = account(api, "Bank"), account(api, "Card", "credit_card")
    balance(api, bank, "2026-03-01", "1000.00")
    balance(api, card, "2026-03-01", "300.00")
    create(api, template="transfer", account_id=bank, to_account_id=card, amount="300")
    body = api.get("/api/net-worth", params={"on": "2026-03-05"}).json()
    assert (body["assets"], body["liabilities"], body["net_worth"]) == ("700.00", "0.00", "700.00")


@pytest.mark.parametrize(
    ("currency", "amount"),
    [("JPY", "12.5"), ("EUR", "12.345"), ("EUR", "0"), ("EUR", "-5.00"), ("EUR", "1e3")],
)
def test_amounts_the_currency_cant_hold_are_rejected(
    api: TestClient, currency: str, amount: str
) -> None:
    bank, food = account(api, "Bank", currency=currency), category(api, "Food", "602")
    form = {"template": "expense", "account_id": bank, "category_id": food, "amount": amount}
    assert create(api, **form).status_code == 422


def test_forms_that_dont_fit_the_template_are_rejected(api: TestClient) -> None:
    bank, food, job = (
        account(api, "Bank"),
        category(api, "Food", "602"),
        category(api, "Job", "705"),
    )
    hidden = category(api, "Old", "629")
    api.patch(f"/api/categories/{hidden}", json={"hidden": True})
    for form in [
        {"template": "expense", "account_id": bank, "category_id": job, "amount": "1"},
        {"template": "income", "account_id": bank, "category_id": food, "amount": "1"},
        {"template": "refund", "account_id": bank, "category_id": job, "amount": "1"},
        {"template": "transfer", "account_id": bank, "to_account_id": bank, "amount": "1"},
        {"template": "expense", "account_id": bank, "category_id": hidden, "amount": "1"},
        {"template": "expense", "account_id": bank, "amount": "1"},
        {"template": "expense", "account_id": 999999, "category_id": food, "amount": "1"},
        {"template": "transfer", "account_id": bank, "amount": "1"},
        {
            "template": "expense",
            "account_id": bank,
            "category_id": food,
            "amount": "1",
            "to_amount": "3",
        },
        {
            "template": "expense",
            "account_id": bank,
            "category_id": food,
            "amount": "1",
            "note": "x" * 1001,
        },
    ]:
        assert create(api, **form).status_code == 422, form


def test_a_note_is_trimmed_and_a_blank_one_is_none(api: TestClient) -> None:
    bank, food = account(api, "Bank"), category(api, "Food", "602")
    form = {"template": "expense", "account_id": bank, "category_id": food, "amount": "1"}
    assert create(api, **form, note="  Market  ").json()["note"] == "Market"
    assert create(api, **form, note="   ").json()["note"] is None


def test_editing_replaces_the_postings_and_net_worth_follows(api: TestClient) -> None:
    bank, food = account(api, "Bank"), category(api, "Food", "602")
    balance(api, bank, "2026-03-01", "1000.00")
    entry = create(api, template="expense", account_id=bank, category_id=food, amount="12.34")
    path = f"/api/entries/{entry.json()['id']}"

    edited = {"template": "expense", "account_id": bank, "category_id": food, "amount": "20"}
    response = api.put(path, json={**edited, "date": "2026-03-06", "note": "Market"})

    assert response.status_code == 200
    assert api.get(path).json() | {"postings": None} == {
        "id": entry.json()["id"],
        "date": "2026-03-06",
        "note": "Market",
        "template": "expense",
        "account_id": bank,
        "category_id": food,
        "to_account_id": None,
        "amount": "20.00",
        "to_amount": None,
        "split": None,
        "postings": None,
        "bank_texts": [],
    }
    assert net_worth(api, "2026-03-05") == "1000.00"
    assert net_worth(api, "2026-03-06") == "980.00"

    assert api.delete(path).status_code == 204
    assert api.get(path).status_code == 404
    assert net_worth(api, "2026-03-06") == "1000.00"


def test_an_entry_keeps_its_template(api: TestClient) -> None:
    bank, savings, food = (
        account(api, "Bank"),
        account(api, "Savings"),
        category(api, "Food", "602"),
    )
    entry = create(api, template="expense", account_id=bank, category_id=food, amount="1")
    transfer = {"template": "transfer", "account_id": bank, "to_account_id": savings, "amount": "1"}
    response = api.put(
        f"/api/entries/{entry.json()['id']}", json={**transfer, "date": "2026-03-05"}
    )
    assert response.status_code == 422


def test_a_hidden_category_stays_on_an_entry_being_edited(api: TestClient) -> None:
    bank, food = account(api, "Bank"), category(api, "Food", "602")
    entry = create(api, template="expense", account_id=bank, category_id=food, amount="1")
    api.patch(f"/api/categories/{food}", json={"hidden": True})
    form = {"template": "expense", "account_id": bank, "category_id": food, "amount": "2"}
    response = api.put(f"/api/entries/{entry.json()['id']}", json={**form, "date": "2026-03-05"})
    assert response.status_code == 200


def test_an_entry_on_a_balance_date_is_already_in_that_balance(api: TestClient) -> None:
    bank, food = account(api, "Bank"), category(api, "Food", "602")
    balance(api, bank, "2026-03-05", "1000.00")
    create(api, template="expense", account_id=bank, category_id=food, amount="50")
    assert net_worth(api, "2026-03-05") == "1000.00"
    assert net_worth(api, "2026-03-06") == "1000.00"


def test_an_account_with_entries_cant_be_deleted_or_change_kind(api: TestClient) -> None:
    bank, food = account(api, "Bank"), category(api, "Food", "602")
    create(api, template="expense", account_id=bank, category_id=food, amount="1")
    assert api.delete(f"/api/accounts/{bank}").status_code == 409
    assert api.patch(f"/api/accounts/{bank}", json={"type": "loan"}).status_code == 422
    assert api.patch(f"/api/accounts/{bank}", json={"type": "investment"}).status_code == 200
    assert any(a["id"] == bank for a in api.get("/api/accounts").json())


def test_missing_entries_are_404(api: TestClient) -> None:
    form = {"template": "expense", "account_id": 1, "category_id": 1, "amount": "1"}
    assert api.get("/api/entries/999999").status_code == 404
    assert api.put("/api/entries/999999", json={**form, "date": "2026-03-05"}).status_code == 404
    assert api.delete("/api/entries/999999").status_code == 404


@pytest.mark.parametrize(
    "form",
    [
        Form(Template.EXPENSE, AccountRef(1, "EUR"), 1234, category_id=7),
        Form(Template.INCOME, AccountRef(1, "JPY"), 5, category_id=8),
        Form(Template.REFUND, AccountRef(2, "EUR"), 1, category_id=7),
        Form(Template.TRANSFER, AccountRef(1, "EUR"), 500, to_account=AccountRef(2, "EUR")),
        Form(
            Template.TRANSFER,
            AccountRef(1, "EUR"),
            90000,
            to_account=AccountRef(3, "USD"),
            to_amount_minor=100000,
        ),
    ],
)
def test_the_form_is_rebuilt_from_its_postings(form: Form) -> None:
    assert form_of(form.template, postings_for(form)) == form


# The journal list and posting codes (#120).


def listed(client: TestClient, **params: Any) -> list[int]:
    return [e["id"] for e in client.get("/api/entries", params=params).json()["entries"]]


def expense(client: TestClient, account_id: int, category_id: int, on: str) -> int:
    form = {"template": "expense", "account_id": account_id, "category_id": category_id}
    return create(client, **form, amount="1.00", date=on).json()["id"]


def test_the_journal_lists_newest_first_then_last_added_first(api: TestClient) -> None:
    bank, food = account(api, "Bank"), category(api, "Food", "602")
    march = expense(api, bank, food, "2026-03-01")
    april_first = expense(api, bank, food, "2026-04-01")
    april_second = expense(api, bank, food, "2026-04-01")
    assert listed(api) == [april_second, april_first, march]


def test_a_template_filter_lists_only_those_newest_first(api: TestClient) -> None:
    """The account's latest adjustment comes first (#161)."""
    bank, other, food = account(api, "Bank"), account(api, "Other"), category(api, "Food", "602")
    form = {"template": "adjustment", "amount": "-1.00"}
    older = create(api, **form, account_id=bank, category_id=food, date="2026-03-01").json()["id"]
    newer = create(api, **form, account_id=bank, date="2026-04-01").json()["id"]
    create(api, **form, account_id=other, date="2026-05-01")
    expense(api, bank, food, "2026-06-01")
    assert listed(api, account_id=bank, template="adjustment") == [newer, older]


def test_the_journal_lists_each_entry_by_its_form(api: TestClient) -> None:
    bank, food = account(api, "Bank"), category(api, "Food", "602")
    create(api, template="expense", account_id=bank, category_id=food, amount="12.34", note="Hi")
    [row] = api.get("/api/entries").json()["entries"]
    del row["id"]
    assert row == {
        "template": "expense",
        "date": "2026-03-05",
        "note": "Hi",
        "account_id": bank,
        "amount": "12.34",
        "category_id": food,
        "to_account_id": None,
        "to_amount": None,
        "split": None,
    }


def test_an_account_filter_includes_transfers_from_both_sides(api: TestClient) -> None:
    bank, savings, other = account(api, "Bank"), account(api, "Savings"), account(api, "Other")
    food = category(api, "Food", "602")
    form = {"template": "transfer", "account_id": bank, "to_account_id": savings}
    transfer = create(api, **form, amount="5.00").json()["id"]
    from_savings = expense(api, savings, food, "2026-03-06")
    expense(api, other, food, "2026-03-07")
    assert listed(api, account_id=savings) == [from_savings, transfer]
    assert listed(api, account_id=bank) == [transfer]


def test_from_and_to_include_their_own_dates(api: TestClient) -> None:
    bank, food = account(api, "Bank"), category(api, "Food", "602")
    ids = [expense(api, bank, food, f"2026-03-0{day}") for day in (1, 2, 3, 4)]
    assert listed(api, **{"from": "2026-03-02", "to": "2026-03-03"}) == [ids[2], ids[1]]


def test_the_journal_comes_in_pages_of_100(api: TestClient) -> None:
    bank, food = account(api, "Bank"), category(api, "Food", "602")
    oldest = expense(api, bank, food, "2026-01-01")
    for _ in range(100):
        expense(api, bank, food, "2026-02-01")
    first = api.get("/api/entries").json()
    assert (len(first["entries"]), first["more"]) == (100, True)
    assert oldest not in [e["id"] for e in first["entries"]]
    last = api.get("/api/entries", params={"offset": 100}).json()
    assert ([e["id"] for e in last["entries"]], last["more"]) == ([oldest], False)


def codes(response: Any) -> set[tuple[Any, ...]]:
    return {(p["code"], p["name"], p["amount"]) for p in response.json()["postings"]}


def test_each_posting_shows_its_pgc_code_and_own_name(api: TestClient) -> None:
    card, food = account(api, "Card", "credit_card"), category(api, "Food", "602")
    response = create(api, template="expense", account_id=card, category_id=food, amount="45.00")
    assert codes(response) == {("602", "Food", "45.00"), ("520.TC", "Card", "-45.00")}
    assert codes(api.get(f"/api/entries/{response.json()['id']}")) == codes(response)


def test_a_default_category_has_no_name_of_its_own(api: TestClient) -> None:
    bank = account(api, "Bank")
    with SessionLocal() as db:  # the autouse fixture emptied the migration's defaults
        now = datetime.now(UTC)
        default = Category(default_key="groceries", parent_code="602", hidden=False, created_at=now)
        db.add(default)
        db.commit()
        groceries = default.id
    response = create(
        api, template="expense", account_id=bank, category_id=groceries, amount="1.00"
    )
    assert codes(response) == {("602", None, "1.00"), ("572", "Bank", "-1.00")}


def test_an_exchange_leg_shows_its_own_code(api: TestClient) -> None:
    bank, dollars = account(api, "Bank"), account(api, "Dollars", currency="USD")
    form = {"template": "transfer", "account_id": bank, "to_account_id": dollars}
    response = create(api, **form, amount="100.00", to_amount="110.00")
    found = {(code, name) for code, name, _ in codes(response)}
    assert {("572", "Bank"), ("572", "Dollars"), ("135.EUR", None), ("135.USD", None)} == found
