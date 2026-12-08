"""Balances with people, part 2: the split template (#182, ADR-0024): plan cases 2-5 and 8-11.

EUR base; fake people and amounts only.
"""

from typing import Any

import pytest

from fullscope.entries.core import AccountRef, Form, Share, Template, even_split, form_of
from fullscope.entries.core import postings_for as make
from fullscope.journal.core import InvalidEntry
from tests.fake_caixabank import movement, xlsx
from tests.test_close import CONFIRM, asks, closed
from tests.test_statement import Statement
from tests.test_transfer_v2 import export, restore

BANK, ANA, BEA, GROCERIES = AccountRef(1, "EUR"), AccountRef(2, "EUR"), AccountRef(3, "EUR"), 9


# 3. Even 10.00 between me and two people: 3.33 each, mine takes the rest
def test_even_with_me_gives_me_the_rest() -> None:
    assert even_split(1000, people=2, with_me=True) == (334, [333, 333])


# 4. Even 10.00 between three people, me not in it: the last person takes the rest
def test_even_without_me_gives_the_last_person_the_rest() -> None:
    assert even_split(1000, people=3, with_me=False) == (0, [333, 333, 334])


def test_even_rounds_half_away_from_zero_once() -> None:
    # 0.05 / 2 = 0.025 -> 0.03; mine is what's left: 0.02
    assert even_split(5, people=1, with_me=True) == (2, [3])
    assert even_split(6000, people=1, with_me=True) == (3000, [3000])


def test_even_needs_a_person() -> None:
    with pytest.raises(InvalidEntry):
        even_split(1000, people=0, with_me=True)


def split(mine: int, *shares: tuple[AccountRef, int], category: int | None = GROCERIES) -> Form:
    total = mine + sum(minor for _, minor in shares)
    people = tuple(Share(ref, minor) for ref, minor in shares)
    return Form(Template.SPLIT, BANK, total, category, my_share_minor=mine, shares=people)


# 2. The postings: paying account -total, my category +my share, each person +their share
def test_postings_and_back() -> None:
    form = split(3000, (ANA, 3000))
    got = [(p.account_id, p.category_id, p.amount_minor) for p in make(form)]
    assert got == [(1, None, -6000), (None, GROCERIES, 3000), (2, None, 3000)]
    assert form_of(Template.SPLIT, make(form)) == form


def test_my_share_of_zero_has_no_category_leg() -> None:
    form = split(0, (ANA, 2000), (BEA, 1000), category=None)
    got = [(p.account_id, p.category_id, p.amount_minor) for p in make(form)]
    assert got == [(1, None, -3000), (2, None, 2000), (3, None, 1000)]
    assert form_of(Template.SPLIT, make(form)) == form


class Book(Statement):
    def __init__(self, client: Any) -> None:
        super().__init__(client)
        self.bank = self.account()
        self.ana = self.account("Ana", "person")
        self.bea = self.account("Bea", "person")
        self.groceries = self.category("Groceries", "602")

    def split(self, on: str = "2026-03-05", amount: str = "60.00", **form: Any) -> Any:
        body = {
            "template": "split",
            "date": on,
            "account_id": self.bank,
            "amount": amount,
            "category_id": self.groceries,
        }
        return self.client.post("/api/entries", json=body | form)

    def owed(self, account_id: int, on: str = "2026-03-31") -> str:
        lines = self.client.get("/api/net-worth", params={"on": on}).json()["lines"]
        return next(line["value"] for line in lines if line["account_id"] == account_id)


@pytest.fixture
def book(signed_in: Any) -> Book:
    return Book(signed_in)


def people(*shares: tuple[int, str]) -> list[dict[str, Any]]:
    return [{"account_id": account_id, "amount": amount} for account_id, amount in shares]


def legs(entry: dict[str, Any]) -> list[tuple[Any, ...]]:
    return [(p["account_id"], p["category_id"], p["amount"]) for p in entry["postings"]]


# 2. A split of 60.00 from the bank: me 30.00 groceries, Ana 30.00
def test_a_split_posts_my_share_and_theirs(book: Book) -> None:
    book.balance(book.bank, "2026-03-01", "100.00")
    response = book.split(split={"my_share": "30.00", "people": people((book.ana, "30.00"))})
    assert response.status_code == 201, response.text
    entry = response.json()
    assert legs(entry) == [
        (book.bank, None, "-60.00"),
        (None, book.groceries, "30.00"),
        (book.ana, None, "30.00"),
    ]
    assert entry["split"] == {"my_share": "30.00", "people": people((book.ana, "30.00"))}
    assert (book.owed(book.bank), book.owed(book.ana)) == ("40.00", "30.00")


# 3. Through the API: even 10.00 between me, Ana and Bea
def test_an_even_split_through_the_api(book: Book) -> None:
    body = {"even": True, "people": [{"account_id": book.ana}, {"account_id": book.bea}]}
    entry = book.split(amount="10.00", split=body).json()
    assert entry["split"] == {
        "my_share": "3.34",
        "people": people((book.ana, "3.33"), (book.bea, "3.33")),
    }


# 4. Through the API: no category means I'm not in an even split
def test_an_even_split_without_me(book: Book) -> None:
    carl = book.account("Carl", "person")
    body = {"even": True, "people": [{"account_id": a} for a in (book.ana, book.bea, carl)]}
    entry = book.split(amount="10.00", category_id=None, split=body).json()
    assert entry["category_id"] is None
    assert entry["split"] == {
        "my_share": "0.00",
        "people": people((book.ana, "3.33"), (book.bea, "3.33"), (carl, "3.34")),
    }


# 5. Refusals
@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("not_the_total", "add up"),
        ("zero_share", "above 0"),
        ("negative_share", "above 0"),
        ("negative_mine", "0 or above"),
        ("same_person_twice", "twice"),
        ("other_currency", "currency"),
        ("not_a_person", "person"),
        ("payer_as_a_person", "person"),
        ("no_people", "person"),
        ("no_split", "person"),
        ("mine_without_category", "category"),
        ("category_without_mine", "category"),
        ("extra_decimals", "decimals"),
        ("even_with_amounts", "even"),
        ("missing_amount", "every share"),
    ],
)
def test_a_wrong_split_is_refused(book: Book, case: str, expected: str) -> None:
    usd = book.account("Dan", "person", "USD")
    savings = book.account("Savings")
    ana = book.ana
    forms: dict[str, dict[str, Any]] = {
        "not_the_total": {"split": {"my_share": "30.00", "people": people((ana, "20.00"))}},
        "zero_share": {"split": {"my_share": "60.00", "people": people((ana, "0.00"))}},
        "negative_share": {"split": {"my_share": "70.00", "people": people((ana, "-10.00"))}},
        "negative_mine": {"split": {"my_share": "-10.00", "people": people((ana, "70.00"))}},
        "same_person_twice": {
            "split": {"my_share": "20.00", "people": people((ana, "20.00"), (ana, "20.00"))}
        },
        "other_currency": {"split": {"my_share": "30.00", "people": people((usd, "30.00"))}},
        "not_a_person": {"split": {"my_share": "30.00", "people": people((savings, "30.00"))}},
        "payer_as_a_person": {
            "account_id": ana,
            "split": {"my_share": "30.00", "people": people((ana, "30.00"))},
        },
        "no_people": {"split": {"my_share": "60.00", "people": []}},
        "no_split": {},
        "mine_without_category": {
            "category_id": None,
            "split": {"my_share": "30.00", "people": people((ana, "30.00"))},
        },
        "category_without_mine": {"split": {"my_share": "0.00", "people": people((ana, "60.00"))}},
        "extra_decimals": {"split": {"my_share": "29.995", "people": people((ana, "30.005"))}},
        "even_with_amounts": {
            "split": {"even": True, "my_share": "30.00", "people": people((ana, "30.00"))}
        },
        "missing_amount": {"split": {"my_share": "30.00", "people": [{"account_id": ana}]}},
    }
    response = book.split(**forms[case])
    assert response.status_code == 422, response.text
    assert expected in response.json()["detail"]
    assert book.client.get("/api/entries").json()["entries"] == []


def test_only_a_split_has_shares(book: Book) -> None:
    response = book.split(
        template="expense", split={"my_share": "30.00", "people": people((book.ana, "30.00"))}
    )
    assert response.status_code == 422


# 8. The statement and the groceries budget count only my share
def test_only_my_share_is_spent(book: Book) -> None:
    book.split(split={"my_share": "30.00", "people": people((book.ana, "30.00"))})
    assert book.lines("2026-03") == {"602": "30.00"}
    limit = {"month": "2026-03", "amount": "100.00", "category_id": book.groceries}
    assert book.client.put("/api/budgets/limits", json=limit).status_code == 200
    got = book.client.get("/api/budgets", params={"month": "2026-03", "today": "2027-01-01"})
    [bar] = got.json()["bars"]
    assert bar["spent"] == "30.00"


# 9. Editing rebuilds the same form; deleting removes every leg
def test_edit_and_delete(book: Book) -> None:
    first = {"my_share": "30.00", "people": people((book.ana, "30.00"))}
    entry = book.split(split=first).json()
    path = f"/api/entries/{entry['id']}"
    listed = book.client.get("/api/entries").json()["entries"]
    assert [(e["template"], e["amount"], e["split"]) for e in listed] == [("split", "60.00", first)]
    second = {"my_share": "20.00", "people": people((book.ana, "20.00"), (book.bea, "20.00"))}
    body = {"template": "split", "date": "2026-03-06", "account_id": book.bank, "amount": "60.00"}
    response = book.client.put(path, json=body | {"category_id": book.groceries, "split": second})
    assert response.status_code == 200, response.text
    assert response.json()["split"] == second
    assert book.owed(book.bea) == "20.00"
    assert book.client.delete(path).status_code == 204
    assert book.client.get("/api/entries").json()["entries"] == []
    on = {"on": "2026-03-31"}
    assert book.client.get("/api/net-worth", params=on).json()["lines"] == []  # nothing left


# My share 0 and a single person: the postings of a transfer, kept as a split
def test_paying_all_for_one_person_stays_a_split(book: Book) -> None:
    body = {"my_share": "0.00", "people": people((book.ana, "60.00"))}
    entry = book.split(category_id=None, split=body).json()
    assert (entry["template"], entry["split"]) == ("split", body)
    assert book.owed(book.ana) == "60.00"


# 11. A split dated in a closed month needs confirmation
def test_a_split_in_a_closed_month_asks_first(book: Book) -> None:
    closed(book)
    body = {"my_share": "30.00", "people": people((book.ana, "30.00"))}
    assert asks(book.split(split=body))
    form = {
        "template": "split",
        "date": "2026-03-05",
        "account_id": book.bank,
        "amount": "60.00",
        "category_id": book.groceries,
        "split": body,
    }
    assert book.client.post("/api/entries", params=CONFIRM, json=form).status_code == 201


def test_a_split_survives_a_backup(book: Book) -> None:
    book.split(split={"my_share": "30.00", "people": people((book.ana, "30.00"))})
    book.split(category_id=None, split={"even": True, "people": [{"account_id": book.bea}]})
    before = export(book.client)
    assert {e["template"] for e in before["entries"]} == {"split"}
    assert restore(book.client, before).status_code == 204
    assert export(book.client) == before


# 10. A split on an imported row must total the row; the row links to the entry
def test_a_split_on_an_imported_money_out_row(book: Book) -> None:
    rows = [
        movement("03/03/2026", income=5, balance=965, label="REFUND"),
        movement("02/03/2026", expense=40, balance=960, label="DINNER"),
    ]
    url = f"/api/accounts/{book.bank}/imports?source=caixabank"
    batch = book.client.post(url, content=xlsx(rows)).json()["batch"]["id"]
    dinner, refund = (r["id"] for r in book.client.get(f"/api/imports/{batch}").json()["rows"])

    def confirm(row_id: int, shares: dict[str, Any]) -> Any:
        choice = {"row_id": row_id, "template": "split", "category_id": book.groceries}
        return book.client.post(
            f"/api/imports/{batch}/confirm", json={"rows": [choice | {"split": shares}]}
        )

    short = {"my_share": "20.00", "people": people((book.ana, "10.00"))}
    assert "add up" in confirm(dinner, short).json()["detail"]
    even = {"even": True, "people": [{"account_id": book.ana}]}
    assert "money in" in confirm(refund, even).json()["detail"]
    assert confirm(dinner, even).status_code == 200
    row = next(
        r for r in book.client.get(f"/api/imports/{batch}").json()["rows"] if r["id"] == dinner
    )
    entry = book.client.get(f"/api/entries/{row['entry_id']}").json()
    assert (entry["date"], entry["split"]) == (
        "2026-03-02",
        {"my_share": "20.00", "people": people((book.ana, "20.00"))},
    )
    assert entry["bank_texts"][0]["label"] == "DINNER"
