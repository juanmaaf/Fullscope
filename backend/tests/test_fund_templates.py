"""Redemption, switch and set cost (#203, ADR-0018, ADR-0020): the plan's template cases.

EUR base unless said; fake accounts and invented amounts only.
"""

from datetime import date
from typing import Any

import pytest

from fullscope.db import SessionLocal
from fullscope.entries.core import AccountRef, Form, Template, form_of
from fullscope.entries.core import postings_for as make
from fullscope.funds import service as funds
from tests.test_statement import Statement
from tests.test_transfer import without_time
from tests.test_transfer_v2 import export, restore

FUND, BANK, OTHER = AccountRef(2, "EUR"), AccountRef(1, "EUR"), AccountRef(3, "EUR")


# The postings, and back to the form (imports rebuild them the same way)
@pytest.mark.parametrize(
    ("form", "legs"),
    [
        (
            Form(Template.REDEMPTION, FUND, 30_000, to_account=BANK, gain_minor=5_000),
            [
                (2, None, None, -30_000),
                (1, None, None, 30_000),
                (None, "133", 2, 5_000),
                (None, "7632", None, -5_000),
            ],
        ),
        (
            Form(Template.REDEMPTION, FUND, 40_000, to_account=BANK, gain_minor=-10_000),
            [
                (2, None, None, -40_000),
                (1, None, None, 40_000),
                (None, "133", 2, -10_000),
                (None, "7632", None, 10_000),
            ],
        ),
        (  # a gain of 0 posts no gain legs
            Form(Template.REDEMPTION, FUND, 1, to_account=BANK),
            [(2, None, None, -1), (1, None, None, 1)],
        ),
        (
            Form(Template.SWITCH, FUND, 60_000, to_account=OTHER, gain_minor=10_000),
            [
                (2, None, None, -60_000),
                (3, None, None, 60_000),
                (None, "133", 2, 10_000),
                (None, "133", 3, -10_000),
            ],
        ),
        (  # set cost: the change to the cost, between 133 and Unexplained changes
            Form(Template.SET_COST, FUND, -2_500),
            [(None, "133", 2, -2_500), (None, "117", None, 2_500)],
        ),
    ],
)
def test_postings_and_back(form: Form, legs: list[tuple[Any, ...]]) -> None:
    made = make(form)
    assert [(p.account_id, p.system_code, p.fund_account_id, p.amount_minor) for p in made] == legs
    assert form_of(form.template, made) == form


def test_a_fee_redemption_posts_to_the_category() -> None:
    form = Form(Template.REDEMPTION, FUND, 1_000, category_id=9, gain_minor=500)
    made = make(form)
    assert [(p.category_id, p.amount_minor) for p in made][:2] == [(None, -1_000), (9, 1_000)]
    assert form_of(Template.REDEMPTION, made) == form


class Book(Statement):
    def __init__(self, client: Any) -> None:
        super().__init__(client)
        self.bank = self.account()
        self.fund = self.account("World fund", "investment")
        self.fees = self.category("Fees", "626")

    def buy(self, fund: int, on: str, amount: str) -> None:
        self.entry(
            template="transfer", date=on, account_id=self.bank, to_account_id=fund, amount=amount
        )

    def send(self, template: str, on: str, amount: str, **form: Any) -> Any:
        body = {"template": template, "date": on, "account_id": self.fund, "amount": amount}
        return self.client.post("/api/entries", json=body | form)

    def redeem(self, on: str, amount: str, **form: Any) -> dict[str, Any]:
        response = self.send("redemption", on, amount, **{"to_account_id": self.bank} | form)
        assert response.status_code == 201, response.text
        return response.json()

    def position(self, fund: int, on: str) -> tuple[int, int, int] | None:
        with SessionLocal() as db:
            found = funds.position_of(db, fund, date.fromisoformat(on))
        return None if found is None else (found.value_minor, found.cost_minor, found.gain_minor)

    def net_worth(self, on: str) -> str:
        return self.client.get("/api/net-worth", params={"on": on}).json()["net_worth"]


@pytest.fixture
def book(signed_in: Any) -> Book:
    return Book(signed_in)


def legs(entry: dict[str, Any]) -> list[tuple[Any, ...]]:
    return [(p["account_id"], p["system_code"], p["amount"]) for p in entry["postings"]]


def bought(book: Book) -> Book:
    """Cost 1,000.00 bought on 05-01; value 1,200.00 on 05-31."""
    book.balance(book.bank, "2026-04-30", "5000.00")
    book.buy(book.fund, "2026-05-01", "1000.00")
    book.balance(book.fund, "2026-05-31", "1200.00")
    return book


# Redemption: 300.00 of a 1,200.00 book value removes 250.00 of the 1,000.00 cost
def test_a_redemption_realises_its_share_of_the_gain(book: Book) -> None:
    bought(book)
    entry = book.redeem("2026-06-15", "300.00")
    assert legs(entry) == [
        (book.fund, None, "-300.00"),
        (book.bank, None, "300.00"),
        (None, "133", "50.00"),
        (None, "7632", "-50.00"),
    ]
    assert book.position(book.fund, "2026-06-15") == (90_000, 75_000, 15_000)
    assert book.position(book.fund, "2026-06-14") == (120_000, 100_000, 20_000)
    assert book.lines("2026-06") == {"7632": "50.00"}


def test_the_row_shows_the_redemption_as_entered(book: Book) -> None:
    bought(book)
    entry = book.redeem("2026-06-15", "300.00")
    assert (entry["template"], entry["account_id"], entry["amount"]) == (
        "redemption",
        book.fund,
        "300.00",
    )
    assert (entry["to_account_id"], entry["category_id"]) == (book.bank, None)


def test_a_value_on_the_same_day_is_end_of_day(book: Book) -> None:
    bought(book)
    book.balance(book.fund, "2026-06-30", "900.00")
    entry = book.redeem("2026-06-30", "300.00")  # book value 1,200.00, not 900.00
    assert legs(entry)[2:] == [(None, "133", "50.00"), (None, "7632", "-50.00")]


def test_two_redemptions_on_the_same_day_each_read_the_day_before(book: Book) -> None:
    bought(book)
    book.redeem("2026-06-15", "300.00")
    second = book.redeem("2026-06-15", "300.00")
    assert legs(second)[2:] == [(None, "133", "50.00"), (None, "7632", "-50.00")]
    assert book.position(book.fund, "2026-06-15") == (60_000, 50_000, 10_000)


def test_rounds_once_half_away_from_zero(book: Book) -> None:
    book.balance(book.bank, "2026-04-30", "5000.00")
    book.buy(book.fund, "2026-05-01", "1000.00")
    book.balance(book.fund, "2026-05-31", "3000.00")
    entry = book.redeem("2026-06-01", "100.00")  # removes 33.333… -> 33.33
    assert legs(entry)[2:] == [(None, "133", "66.67"), (None, "7632", "-66.67")]


def test_a_loss(book: Book) -> None:
    book.balance(book.bank, "2026-04-30", "5000.00")
    book.buy(book.fund, "2026-05-01", "1000.00")
    book.balance(book.fund, "2026-05-31", "800.00")
    entry = book.redeem("2026-06-01", "400.00")  # removes 500.00
    assert legs(entry)[2:] == [(None, "133", "-100.00"), (None, "7632", "100.00")]
    assert book.lines("2026-06") == {"7632": "-100.00"}


def test_the_whole_holding_removes_all_the_cost(book: Book) -> None:
    book.balance(book.bank, "2026-04-30", "5000.00")
    book.buy(book.fund, "2026-05-01", "1000.00")
    book.balance(book.fund, "2026-05-31", "1180.00")
    entry = book.redeem("2026-06-01", "1203.17", whole=True)
    assert legs(entry)[2:] == [(None, "133", "203.17"), (None, "7632", "-203.17")]


def test_without_a_value_or_entry_before_it_is_refused(book: Book) -> None:
    book.balance(book.bank, "2026-04-30", "5000.00")
    book.buy(book.fund, "2026-06-01", "1000.00")  # same day: not before it
    response = book.send("redemption", "2026-06-01", "100.00", to_account_id=book.bank)
    assert response.status_code == 422
    assert response.json()["detail"] == "Record the fund's value first."


def test_a_fee_taken_by_redeeming_units(book: Book) -> None:
    book.balance(book.bank, "2026-04-30", "5000.00")
    book.buy(book.fund, "2026-05-01", "1000.00")
    book.balance(book.fund, "2026-05-31", "2000.00")
    entry = book.redeem("2026-06-01", "10.00", to_account_id=None, category_id=book.fees)
    assert legs(entry)[1:] == [
        (None, None, "10.00"),
        (None, "133", "5.00"),
        (None, "7632", "-5.00"),
    ]
    assert book.lines("2026-06") == {"626": "10.00", "7632": "5.00"}


def test_editing_a_redemption_recomputes_its_legs(book: Book) -> None:
    bought(book)
    entry = book.redeem("2026-06-15", "300.00")
    body = {
        "template": "redemption",
        "date": "2026-06-15",
        "account_id": book.fund,
        "amount": "600.00",
        "to_account_id": book.bank,
    }
    response = book.client.put(f"/api/entries/{entry['id']}", json=body)
    assert response.status_code == 200, response.text
    # Its own old legs don't count: 600.00 of 1,200.00 removes 500.00
    assert legs(response.json())[2:] == [(None, "133", "100.00"), (None, "7632", "-100.00")]


def test_editing_reads_the_book_value_before_the_new_date(book: Book) -> None:
    bought(book)
    book.balance(book.fund, "2026-06-30", "1500.00")
    entry = book.redeem("2026-06-15", "300.00")
    body = {
        "template": "redemption",
        "date": "2026-07-01",
        "account_id": book.fund,
        "amount": "300.00",
        "to_account_id": book.bank,
    }
    response = book.client.put(f"/api/entries/{entry['id']}", json=body)
    # Book value 1,500.00 on 06-30, cost 1,000.00: removes 200.00
    assert legs(response.json())[2:] == [(None, "133", "100.00"), (None, "7632", "-100.00")]


# Switch: 600.00 from A to an empty B carries 100.00 of gain
def test_a_switch_carries_the_gain(book: Book) -> None:
    bought(book)
    other = book.account("Bond fund", "investment")
    response = book.send("switch", "2026-06-15", "600.00", to_account_id=other)
    assert response.status_code == 201, response.text
    assert legs(response.json()) == [
        (book.fund, None, "-600.00"),
        (other, None, "600.00"),
        (None, "133", "100.00"),
        (None, "133", "-100.00"),
    ]
    assert book.position(book.fund, "2026-06-15") == (60_000, 50_000, 10_000)
    assert book.position(other, "2026-06-15") == (60_000, 50_000, 10_000)
    assert book.month("2026-06")["income"] == []
    assert book.net_worth("2026-06-14") == book.net_worth("2026-06-15") == "5200.00"


def test_pension_plans_switch_between_themselves(book: Book) -> None:
    plan = book.account("Plan A", "pension")
    other = book.account("Plan B", "pension")
    book.buy(plan, "2026-05-01", "1000.00")
    book.balance(plan, "2026-05-31", "1200.00")
    body = {"template": "switch", "date": "2026-06-15", "account_id": plan, "amount": "600.00"}
    response = book.client.post("/api/entries", json=body | {"to_account_id": other})
    assert response.status_code == 201, response.text
    assert book.position(other, "2026-06-15") == (60_000, 50_000, 10_000)


# Set cost: the typed figure becomes the fund's cost; net worth doesn't change
def test_set_cost(book: Book) -> None:
    book.balance(book.fund, "2026-05-31", "1200.00")  # values only: cost 1,200.00, gain 0
    response = book.send("set_cost", "2026-05-31", "1000.00")
    assert response.status_code == 201, response.text
    entry = response.json()
    assert legs(entry) == [(None, "133", "-200.00"), (None, "117", "200.00")]
    assert (entry["account_id"], entry["amount"]) == (book.fund, "-200.00")  # the change
    assert book.position(book.fund, "2026-05-31") == (120_000, 100_000, 20_000)
    assert book.net_worth("2026-05-31") == "1200.00"
    assert book.month("2026-05")["income"] == []


def test_editing_set_cost_reads_the_cost_without_it(book: Book) -> None:
    book.balance(book.fund, "2026-05-31", "1200.00")
    entry = book.send("set_cost", "2026-05-31", "1000.00").json()
    body = {"template": "set_cost", "date": "2026-05-31", "account_id": book.fund}
    response = book.client.put(f"/api/entries/{entry['id']}", json=body | {"amount": "1100.00"})
    assert legs(response.json()) == [(None, "133", "-100.00"), (None, "117", "100.00")]


def test_the_fund_shows_its_set_cost_in_its_journal(book: Book) -> None:
    book.balance(book.fund, "2026-05-31", "1200.00")
    book.send("set_cost", "2026-05-31", "1000.00")
    rows = book.client.get("/api/entries", params={"account_id": book.fund}).json()["entries"]
    assert [row["template"] for row in rows] == ["set_cost"]


@pytest.mark.parametrize(
    ("amount", "detail"),
    [("1200.00", "The fund's cost is already 1200.00."), ("-1.00", "A cost can't be below 0.")],
)
def test_set_cost_refusals(book: Book, amount: str, detail: str) -> None:
    book.balance(book.fund, "2026-05-31", "1200.00")
    response = book.send("set_cost", "2026-05-31", amount)
    assert response.status_code == 422
    assert response.json()["detail"] == detail


def test_set_cost_needs_a_value(book: Book) -> None:
    response = book.send("set_cost", "2026-05-31", "1000.00")
    assert response.json()["detail"] == "Record the fund's value first."


# Refusals
def test_refusals(book: Book) -> None:
    bought(book)
    dollars = book.account("Dollar fund", "investment", "USD")
    dollar_bank = book.account("Dollar bank", "cash", "USD")
    plan = book.account("Plan", "pension")
    cases = [
        (("switch", book.fund, dollars), "A switch stays in the fund's currency, EUR."),
        (("redemption", book.fund, dollar_bank), "A redemption stays in the fund's currency, EUR."),
        (("redemption", book.bank, book.fund), "Choose a fund or a pension plan."),
        (("switch", book.bank, book.fund), "Choose a fund or a pension plan."),
        (("set_cost", book.bank, None), "Choose a fund or a pension plan."),
        (("switch", book.fund, plan), "A switch goes to another fund of the same kind."),
        (("switch", book.fund, book.bank), "A switch goes to another fund of the same kind."),
        (("redemption", book.fund, plan), "Between funds, use a switch."),
        (("switch", book.fund, book.fund), "Choose two different accounts."),
    ]
    for (template, account, to), detail in cases:
        body = {"template": template, "date": "2026-06-15", "account_id": account}
        body |= {"amount": "100.00", "to_account_id": to}
        response = book.client.post("/api/entries", json=body)
        assert (response.status_code, response.json()["detail"]) == (422, detail), body


def test_whole_is_only_for_a_redemption_or_a_switch(book: Book) -> None:
    response = book.client.post(
        "/api/entries",
        json={
            "template": "transfer",
            "date": "2026-06-15",
            "account_id": book.bank,
            "to_account_id": book.fund,
            "amount": "1.00",
            "whole": True,
        },
    )
    assert response.json()["detail"] == "Only a redemption or a switch takes the whole holding."


def test_a_fund_with_a_set_cost_cant_be_deleted_or_stop_being_a_fund(book: Book) -> None:
    book.balance(book.fund, "2026-05-31", "1200.00")
    book.send("set_cost", "2026-05-31", "1000.00")
    assert book.client.delete(f"/api/accounts/{book.fund}").status_code == 409
    response = book.client.patch(f"/api/accounts/{book.fund}", json={"type": "other_asset"})
    assert response.status_code == 422
    assert book.client.patch(f"/api/accounts/{book.fund}", json={"type": "pension"}).is_success


# A USD fund: the realised gain is translated at the rate on or before its date
def test_a_dollar_fund(book: Book) -> None:
    bank = book.account("Dollar bank", "cash", "USD")
    fund = book.account("Dollar fund", "investment", "USD")
    book.client.put("/api/rates/USD/2026-06-01", json={"rate": "0.9"})
    book.entry(
        template="transfer",
        date="2026-05-01",
        account_id=bank,
        to_account_id=fund,
        amount="1000.00",
    )
    book.balance(fund, "2026-05-31", "1200.00")
    body = {"template": "redemption", "date": "2026-06-15", "account_id": fund}
    response = book.client.post(
        "/api/entries", json=body | {"amount": "300.00", "to_account_id": bank}
    )
    assert legs(response.json())[2:] == [(None, "133", "50.00"), (None, "7632", "-50.00")]
    assert book.lines("2026-06") == {"7632": "45.00"}


# Export and import keep the 133 postings and their funds
def test_a_file_with_redemptions_switches_and_set_cost_round_trips(book: Book) -> None:
    bought(book)
    other = book.account("Bond fund", "investment")
    book.redeem("2026-06-15", "300.00")
    assert book.send("switch", "2026-06-16", "300.00", to_account_id=other).is_success
    assert book.send("set_cost", "2026-06-30", "450.00").is_success  # cost 500.00 before
    before = export(book.client)
    funds_named = [p["fund"] for e in before["entries"] for p in e["postings"] if p["fund"]]
    assert funds_named == ["World fund", "World fund", "Bond fund", "World fund"]
    assert restore(book.client, before).status_code == 204
    assert without_time(export(book.client)) == without_time(before)


def test_a_file_whose_gain_legs_name_another_fund_is_refused(book: Book) -> None:
    bought(book)
    book.account("Bond fund", "investment")
    book.redeem("2026-06-15", "300.00")
    data = export(book.client)
    redemption = data["entries"][-1]
    assert redemption["template"] == "redemption"
    redemption["postings"][2]["fund"] = "Bond fund"
    response = restore(book.client, data)
    assert response.status_code == 422
    assert "don't make a redemption" in response.json()["detail"]
