"""Confirming fund buys (#204, ADR-0026): the plan's buy cases, by number.

EUR base; a fake Bank with 1000.00 on 28 Feb and a World fund. The buy is always operated on
2 Mar and settled on 4 Mar, for 300.00, unless said. Fake data only.
"""

from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from tests import fake_inversis, fake_inversis_funds
from tests.fake_inversis_funds import operation
from tests.test_fund_templates import Book
from tests.test_imports_api import detail
from tests.test_imports_transfers import entries, transfer
from tests.test_transfer_v2 import export, restore

ISIN, OTHER_ISIN = "IE0000000001", "IE0000000002"
EUROPE = "EXAMPLE EUROPE INDEX FUND EUR ACC"
BUY = operation(order="1")
OTHER_BUY = operation(order="2", isin=OTHER_ISIN, fund=EUROPE)


@pytest.fixture
def book(signed_in: TestClient) -> Book:
    book = Book(signed_in)
    book.balance(book.bank, "2026-02-28", "1000.00")
    set_isin(book, book.fund, ISIN)
    return book


def set_isin(book: Book, account_id: int, isin: str) -> None:
    response = book.client.patch(f"/api/accounts/{account_id}", json={"isin": isin})
    assert response.status_code == 200, response.text


def isin_of(book: Book, account_id: int) -> str | None:
    accounts = book.client.get("/api/accounts").json()
    return next(a["isin"] for a in accounts if a["id"] == account_id)


def other_fund(book: Book, isin: str = OTHER_ISIN) -> int:
    fund = book.account("Europe fund", "investment")
    set_isin(book, fund, isin)
    return fund


def paid(
    concept: str = "EXAMPLE GLOBAL",
    *,
    day: str = "02/03/2026",
    value_day: str = "04/03/2026",
    amount: str = "-300,00",
) -> str:
    """A cash row that pays a buy, with the fund's name cut short."""
    return fake_inversis.movement(
        day, value_day=value_day, kind="SUSCRIPCION FALSA", concept=concept, amount=amount
    )


def send(book: Book, source: str, content: bytes) -> int:
    url = f"/api/accounts/{book.bank}/imports?source={source}"
    response = book.client.post(url, content=content)
    assert response.status_code == 201, response.text
    return response.json()["batch"]["id"]


def cash_file(book: Book, *movements: str) -> int:
    return send(book, "inversis", fake_inversis.html(list(movements)))


def funds_file(book: Book, *operations: str) -> int:
    return send(book, "inversis_funds", fake_inversis_funds.html(list(operations)))


def cash_rows(book: Book, batch_id: int) -> list[dict[str, Any]]:
    return detail(book.client, batch_id)["rows"]


def fund_rows(book: Book, batch_id: int) -> list[dict[str, Any]]:
    return detail(book.client, batch_id)["fund_rows"]


def suggested(book: Book, batch_id: int) -> list[int | None]:
    """The cash row suggested for each buy."""
    pairs = [row["buy"]["pair"] for row in fund_rows(book, batch_id)]
    return [None if pair is None else pair["row_id"] for pair in pairs]


def confirm(book: Book, batch_id: int, *choices: dict[str, Any], **params: str) -> httpx2.Response:
    url = f"/api/imports/{batch_id}/confirm"
    return book.client.post(url, json={"rows": choices}, params=params)


def done(response: httpx2.Response) -> None:
    assert response.status_code == 200, response.text


def undo(book: Book, batch_id: int) -> None:
    assert book.client.delete(f"/api/imports/{batch_id}").status_code == 204


def one_buy(book: Book) -> dict[str, Any]:
    """The journal's only entry, checked to be the 300.00 buy on its operation date."""
    [made] = entries(book.client)
    assert (made["template"], made["date"], made["amount"]) == ("transfer", "2026-03-02", "300.00")
    assert (made["account_id"], made["to_account_id"]) == (book.bank, book.fund)
    assert book.position(book.fund, "2026-03-02") == (30000, 30000, 0)
    assert book.position(book.bank, "2026-03-31") == (70000, 70000, 0)
    return made


def paired_buy(book: Book) -> tuple[int, int]:
    """A buy confirmed with its open cash row: the fund batch and the cash batch."""
    cash, funds = cash_file(book, paid()), funds_file(book, BUY)
    [sent], [buy] = cash_rows(book, cash), fund_rows(book, funds)
    done(confirm(book, funds, transfer(buy, book.fund, pair_row_id=sent["id"])))
    return funds, cash


# 1. An open cash row
def test_a_buy_and_its_open_cash_row_make_one_entry(book: Book) -> None:
    cash, funds = cash_file(book, paid()), funds_file(book, BUY)
    [sent], [buy] = cash_rows(book, cash), fund_rows(book, funds)
    pair = {
        "row_id": sent["id"],
        "entry_id": None,
        "account_id": book.bank,
        "date": "2026-03-02",
        "label": "SUSCRIPCION FALSA EXAMPLE GLOBAL",
    }
    assert buy["buy"] == {
        "accounts": [book.fund],
        "pair": pair,
        "pairs": [pair],
        "conflict": None,
    }
    before = book.net_worth("2026-03-02")
    done(confirm(book, funds, transfer(buy, book.fund, pair_row_id=sent["id"])))
    made = one_buy(book)
    assert cash_rows(book, cash)[0]["entry_id"] == made["id"]
    [buy] = fund_rows(book, funds)
    assert (buy["entry_ids"], buy["buy"]) == ([made["id"]], None)
    assert book.net_worth("2026-03-02") == before == "1000.00"


# 2. The cash row is already a transfer to the fund
def test_a_buy_links_to_the_transfer_its_cash_row_made(book: Book) -> None:
    cash = cash_file(book, paid())
    done(confirm(book, cash, transfer(cash_rows(book, cash)[0], book.fund)))
    made = one_buy(book)
    funds = funds_file(book, BUY)
    [buy] = fund_rows(book, funds)
    assert buy["buy"]["pair"] == {
        "row_id": None,
        "entry_id": made["id"],
        "account_id": book.fund,
        "date": "2026-03-02",
        "label": "SUSCRIPCION FALSA EXAMPLE GLOBAL",
    }
    done(confirm(book, funds, transfer(buy, book.fund, pair_entry_id=made["id"])))
    assert one_buy(book)["id"] == made["id"]
    assert fund_rows(book, funds)[0]["entry_ids"] == [made["id"]]


def test_a_transfer_another_buy_links_to_is_not_offered_again(book: Book) -> None:
    paired_buy(book)
    again = funds_file(book, operation(order="9"))
    [buy] = fund_rows(book, again)
    assert (buy["buy"]["pairs"], buy["buy"]["conflict"]) == ([], None)


# 3. The buy first, the cash file later
def test_a_cash_row_imported_later_links_to_the_buy(book: Book) -> None:
    funds = funds_file(book, BUY)
    done(confirm(book, funds, transfer(fund_rows(book, funds)[0], book.fund)))
    made = one_buy(book)
    cash = cash_file(book, paid())
    [sent] = cash_rows(book, cash)
    assert sent["suggestion"]["pair"]["entry_id"] == made["id"]
    done(confirm(book, cash, transfer(sent, book.fund, pair_entry_id=made["id"])))
    assert one_buy(book)["id"] == made["id"]
    assert cash_rows(book, cash)[0]["entry_id"] == made["id"]


# 4 and 5. Both dates and the exact amount
@pytest.mark.parametrize(
    ("settled", "row", "matches"),
    [
        ("2026-03-04", paid(value_day="05/03/2026"), False),  # only the operation date
        ("2026-03-04", paid(day="03/03/2026"), False),  # only the settlement date
        ("2026-03-07", paid(value_day="07/03/2026"), True),  # 5 days after the operation
        ("2026-03-01", paid(value_day="01/03/2026"), True),  # 1 day before it
        ("2026-03-04", paid(amount="-300,01"), False),
        ("2026-03-04", paid(amount="+300,00"), False),  # money in
    ],
)
def test_a_cash_row_matches_on_both_dates_and_the_exact_amount(
    book: Book, settled: str, row: str, matches: bool
) -> None:
    cash = cash_file(book, row)
    funds = funds_file(book, operation(order="1", settled=settled))
    [sent] = cash_rows(book, cash)
    assert suggested(book, funds) == [sent["id"] if matches else None]
    [buy] = fund_rows(book, funds)
    assert len(buy["buy"]["pairs"]) == matches
    if not matches:
        response = confirm(book, funds, transfer(buy, book.fund, pair_row_id=sent["id"]))
        assert response.status_code == 422
        assert entries(book.client) == []


def test_a_skipped_cash_row_or_one_in_another_account_does_not_match(book: Book) -> None:
    cash = cash_file(book, paid())
    ids = {"row_ids": [cash_rows(book, cash)[0]["id"]]}
    done(book.client.post(f"/api/imports/{cash}/skip", json=ids))
    second = book.account("Second bank")
    url = f"/api/accounts/{second}/imports?source=inversis"
    assert book.client.post(url, content=fake_inversis.html([paid()])).status_code == 201
    funds = funds_file(book, BUY)
    assert fund_rows(book, funds)[0]["buy"]["pairs"] == []


# 6. Two funds, same amount and dates
def test_names_tell_two_buys_apart(book: Book) -> None:
    cash = cash_file(book, paid("EXAMPLE EUROPE"), paid("EXAMPLE GLOBAL"))
    funds = funds_file(book, BUY, OTHER_BUY)
    europe, world = (row["id"] for row in cash_rows(book, cash))
    assert suggested(book, funds) == [world, europe]


def test_a_tie_names_don_t_settle_is_left_to_the_user(book: Book) -> None:
    other = other_fund(book)
    cash = cash_file(book, paid("EXAMPLE"), paid("EXAMPLE FUND EUR", value_day="04/03/2026"))
    funds = funds_file(book, BUY, OTHER_BUY)
    first, second = (row["id"] for row in cash_rows(book, cash))
    assert suggested(book, funds) == [None, None]
    buy, other_buy = fund_rows(book, funds)
    assert [pair["row_id"] for pair in buy["buy"]["pairs"]] == [first, second]
    choices = (
        transfer(buy, book.fund, pair_row_id=second),
        transfer(other_buy, other, pair_row_id=first),
    )
    done(confirm(book, funds, *choices))
    assert len(entries(book.client)) == 2


def test_a_transfer_already_made_to_the_fund_wins_over_an_open_row(book: Book) -> None:
    cash = cash_file(book, paid("X"), paid("Y"))
    first, second = cash_rows(book, cash)
    done(confirm(book, cash, transfer(first, book.fund)))
    funds = funds_file(book, BUY, OTHER_BUY)
    made = entries(book.client)[0]["id"]
    pairs = [row["buy"]["pair"] for row in fund_rows(book, funds)]
    assert [(p["row_id"], p["entry_id"]) for p in pairs] == [(None, made), (second["id"], None)]


def test_two_buys_can_t_take_the_same_cash_row(book: Book) -> None:
    other = other_fund(book)
    cash, funds = cash_file(book, paid()), funds_file(book, BUY, OTHER_BUY)
    sent = cash_rows(book, cash)[0]["id"]
    buy, other_buy = fund_rows(book, funds)
    choices = (transfer(buy, book.fund, pair_row_id=sent), transfer(other_buy, other))
    taken = choices[1] | {"pair_row_id": sent}
    assert confirm(book, funds, choices[0], taken).status_code == 422
    assert entries(book.client) == []
    # Alone is fine: the only candidate goes to the first buy, so nothing is asked.
    done(confirm(book, funds, *choices))


# 7. The cash row is something else
def test_a_cash_row_recorded_as_an_expense_is_a_conflict(book: Book) -> None:
    cash = cash_file(book, paid())
    expense = {"template": "expense", "category_id": book.fees}
    done(confirm(book, cash, {"row_id": cash_rows(book, cash)[0]["id"], **expense}))
    [made] = entries(book.client)
    conflicts(book, made)


def test_a_cash_row_recorded_as_a_transfer_to_another_fund_is_a_conflict(book: Book) -> None:
    cash = cash_file(book, paid())
    done(confirm(book, cash, transfer(cash_rows(book, cash)[0], other_fund(book))))
    [made] = entries(book.client)
    conflicts(book, made)


def conflicts(book: Book, made: dict[str, Any]) -> None:
    """The buy names the entry in its way, and can't be confirmed alone or with it."""
    funds = funds_file(book, BUY)
    [buy] = fund_rows(book, funds)
    assert (buy["buy"]["pair"], buy["buy"]["pairs"]) == (None, [])
    assert buy["buy"]["conflict"]["entry_id"] == made["id"]
    alone = transfer(buy, book.fund)
    for choice in (alone, alone | {"pair_entry_id": made["id"]}):
        assert confirm(book, funds, choice, confirm_alone="true").status_code == 422
    assert entries(book.client) == [made]
    assert fund_rows(book, funds)[0]["entry_ids"] == []


def europe_paid_as_an_expense(book: Book) -> tuple[int, dict[str, Any], dict[str, Any]]:
    """World and Europe buys with equal amounts and dates. World's cash row is open, Europe's
    is an expense: the bank holds 700.00. Returns the fund batch and a choice for each buy."""
    cash = cash_file(book, paid(), paid("EXAMPLE EUROPE"))
    world_row, europe_row = cash_rows(book, cash)
    expense = {"template": "expense", "category_id": book.fees}
    done(confirm(book, cash, {"row_id": europe_row["id"], **expense}))
    [made] = entries(book.client)
    funds = funds_file(book, BUY, OTHER_BUY)
    world, europe = fund_rows(book, funds)
    assert [pair["row_id"] for pair in europe["buy"]["pairs"]] == [world_row["id"]]
    assert europe["buy"]["conflict"]["entry_id"] == made["id"]
    with_row = transfer(world, book.fund, pair_row_id=world_row["id"])
    return funds, with_row, transfer(europe, other_fund(book))


def nothing_saved(book: Book, funds: int) -> None:
    assert len(entries(book.client)) == 1
    assert book.position(book.bank, "2026-03-31") == (70000, 70000, 0)
    assert [row["entry_ids"] for row in fund_rows(book, funds)] == [[], []]


@pytest.mark.parametrize("params", [{}, {"confirm_alone": "true"}])
def test_a_conflict_stays_when_another_buy_takes_the_only_candidate(
    book: Book, params: dict[str, str]
) -> None:
    funds, world, europe = europe_paid_as_an_expense(book)
    assert confirm(book, funds, world, europe, **params).status_code == 422
    nothing_saved(book, funds)


def test_confirming_alone_with_a_candidate_never_overrides_a_conflict(book: Book) -> None:
    funds, _, europe = europe_paid_as_an_expense(book)
    response = confirm(book, funds, europe)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "pair_exists"
    assert confirm(book, funds, europe, confirm_alone="true").status_code == 422
    nothing_saved(book, funds)


def test_a_conflict_does_not_stop_a_buy_with_its_cash_row(book: Book) -> None:
    funds, world, _ = europe_paid_as_an_expense(book)
    assert fund_rows(book, funds)[0]["buy"]["conflict"] is not None
    done(confirm(book, funds, world))
    assert len(entries(book.client)) == 2


def test_a_transfer_edited_to_another_amount_is_a_conflict(book: Book) -> None:
    cash = cash_file(book, paid())
    done(confirm(book, cash, transfer(cash_rows(book, cash)[0], book.fund)))
    [made] = entries(book.client)
    form = {
        "template": "transfer",
        "date": "2026-03-02",
        "account_id": book.bank,
        "to_account_id": book.fund,
        "amount": "100.00",
    }
    done(book.client.put(f"/api/entries/{made['id']}", json=form))
    [made] = entries(book.client)
    assert made["amount"] == "100.00"
    conflicts(book, made)


def asks_for_a_pair(response: httpx2.Response, buy: dict[str, Any]) -> None:
    assert response.status_code == 409
    assert response.json()["detail"] == {"code": "pair_exists", "row_ids": [buy["id"]]}


def test_another_open_buy_s_transfer_is_no_conflict_but_asks(book: Book) -> None:
    cash = cash_file(book, paid())
    done(confirm(book, cash, transfer(cash_rows(book, cash)[0], book.fund)))
    made = one_buy(book)
    funds = funds_file(book, BUY, OTHER_BUY)
    world, europe = fund_rows(book, funds)
    assert world["buy"]["pair"]["entry_id"] == made["id"]
    assert (europe["buy"]["pairs"], europe["buy"]["conflict"]) == ([], None)
    alone = transfer(europe, other_fund(book))
    asks_for_a_pair(confirm(book, funds, alone), europe)
    assert one_buy(book) == made
    done(confirm(book, funds, alone, confirm_alone="true"))
    assert len(entries(book.client)) == 2


def test_another_buy_taking_its_transfer_in_the_same_confirm_asks_nothing(book: Book) -> None:
    cash = cash_file(book, paid())
    done(confirm(book, cash, transfer(cash_rows(book, cash)[0], book.fund)))
    made = one_buy(book)
    funds = funds_file(book, BUY, OTHER_BUY)
    world, europe = fund_rows(book, funds)
    choices = (
        transfer(world, book.fund, pair_entry_id=made["id"]),
        transfer(europe, other_fund(book)),
    )
    done(confirm(book, funds, *choices))
    assert len(entries(book.client)) == 2


def test_a_transfer_the_other_buy_doesn_t_take_asks(book: Book) -> None:
    # Europe's cash row was recorded as a transfer to World by mistake.
    cash = cash_file(book, paid("EXAMPLE EUROPE"), paid())
    europe_row, world_row = cash_rows(book, cash)
    done(confirm(book, cash, transfer(europe_row, book.fund)))
    made = one_buy(book)
    funds = funds_file(book, BUY, OTHER_BUY)
    world, europe = fund_rows(book, funds)
    choices = (
        transfer(world, book.fund, pair_row_id=world_row["id"]),
        transfer(europe, other_fund(book)),
    )
    asks_for_a_pair(confirm(book, funds, *choices), europe)
    assert one_buy(book) == made
    assert [row["entry_ids"] for row in fund_rows(book, funds)] == [[], []]
    done(confirm(book, funds, *choices, confirm_alone="true"))
    assert len(entries(book.client)) == 3


# 8. Undo
@pytest.mark.parametrize("funds_first", [True, False])
@pytest.mark.parametrize("cash_confirmed_first", [True, False])
def test_undoing_either_import_keeps_the_entry_for_the_other(
    book: Book, cash_confirmed_first: bool, funds_first: bool
) -> None:
    if cash_confirmed_first:
        cash = cash_file(book, paid())
        done(confirm(book, cash, transfer(cash_rows(book, cash)[0], book.fund)))
        funds = funds_file(book, BUY)
        pair = {"pair_entry_id": entries(book.client)[0]["id"]}
        done(confirm(book, funds, transfer(fund_rows(book, funds)[0], book.fund, **pair)))
    else:
        funds, cash = paired_buy(book)
    first, second = (funds, cash) if funds_first else (cash, funds)
    made = one_buy(book)
    undo(book, first)
    assert one_buy(book)["id"] == made["id"]
    undo(book, second)
    assert entries(book.client) == []


# 9. The fund's account, by ISIN and currency
def test_without_an_account_with_the_isin_one_is_created_first(book: Book) -> None:
    set_isin(book, book.fund, OTHER_ISIN)
    book.account("Dollar fund", "investment", "USD")
    funds = funds_file(book, BUY)
    [buy] = fund_rows(book, funds)
    assert buy["buy"]["accounts"] == []
    assert confirm(book, funds, transfer(buy, book.fund)).status_code == 422
    form = {"name": buy["fund"], "type": "investment", "currency": "EUR", "isin": buy["isin"]}
    made = book.client.post("/api/accounts", json=form).json()["id"]
    assert fund_rows(book, funds)[0]["buy"]["accounts"] == [made]
    done(confirm(book, funds, transfer(buy, made)))
    assert book.position(made, "2026-03-02") == (30000, 30000, 0)
    assert isin_of(book, book.fund) == OTHER_ISIN


def test_an_account_without_an_isin_gets_it(book: Book) -> None:
    set_isin(book, book.fund, "")
    second = operation("2026-03-09", settled="2026-03-11", order="2")
    funds = funds_file(book, BUY, second)
    buys = fund_rows(book, funds)
    assert [row["buy"]["accounts"] for row in buys] == [[], []]
    done(confirm(book, funds, *(transfer(row, book.fund) for row in buys)))
    assert isin_of(book, book.fund) == ISIN


def test_one_account_without_an_isin_can_t_take_two_funds(book: Book) -> None:
    set_isin(book, book.fund, "")
    funds = funds_file(book, BUY, OTHER_BUY)
    choices = [transfer(row, book.fund) for row in fund_rows(book, funds)]
    assert confirm(book, funds, *choices).status_code == 422
    assert (entries(book.client), isin_of(book, book.fund)) == ([], None)


def test_a_cash_row_s_transfer_to_a_fund_without_an_isin_matches(book: Book) -> None:
    set_isin(book, book.fund, "")
    cash = cash_file(book, paid())
    done(confirm(book, cash, transfer(cash_rows(book, cash)[0], book.fund)))
    funds = funds_file(book, BUY)
    [buy] = fund_rows(book, funds)
    pair = buy["buy"]["pair"]
    assert pair["account_id"] == book.fund
    done(confirm(book, funds, transfer(buy, book.fund, pair_entry_id=pair["entry_id"])))
    one_buy(book)
    assert isin_of(book, book.fund) == ISIN


def test_with_two_accounts_the_user_chooses(book: Book) -> None:
    pension = book.account("Pension", "pension")
    set_isin(book, pension, ISIN)
    unrelated = book.account("No ISIN", "investment")
    funds = funds_file(book, BUY)
    [buy] = fund_rows(book, funds)
    assert sorted(buy["buy"]["accounts"]) == sorted([book.fund, pension])
    missing = {"row_id": buy["id"], "template": "transfer"}
    for wrong in (missing, transfer(buy, unrelated), transfer(buy, book.bank)):
        assert confirm(book, funds, wrong).status_code == 422
    done(confirm(book, funds, transfer(buy, pension)))
    assert book.position(pension, "2026-03-02") == (30000, 30000, 0)


def test_a_transfer_to_the_other_account_with_the_isin_is_not_this_choice(book: Book) -> None:
    pension = book.account("Pension", "pension")
    set_isin(book, pension, ISIN)
    cash = cash_file(book, paid())
    done(confirm(book, cash, transfer(cash_rows(book, cash)[0], book.fund)))
    funds = funds_file(book, BUY)
    [buy] = fund_rows(book, funds)
    pair = {"pair_entry_id": buy["buy"]["pair"]["entry_id"]}
    assert confirm(book, funds, transfer(buy, pension, **pair)).status_code == 422
    one_buy(book)


# 10. Alone while a candidate exists
def test_confirming_alone_with_a_candidate_asks_first(book: Book) -> None:
    cash_file(book, paid())
    funds = funds_file(book, BUY)
    [buy] = fund_rows(book, funds)
    response = confirm(book, funds, transfer(buy, book.fund))
    assert response.status_code == 409
    assert response.json()["detail"] == {"code": "pair_exists", "row_ids": [buy["id"]]}
    assert entries(book.client) == []
    done(confirm(book, funds, transfer(buy, book.fund), confirm_alone="true"))
    one_buy(book)


# 11. All or none, oldest first, closed months, other operations
def test_buys_are_confirmed_oldest_first(book: Book) -> None:
    later = operation("2026-03-09", settled="2026-03-11", order="2", amount="50.00")
    funds = funds_file(book, later, BUY)
    done(confirm(book, funds, *(transfer(row, book.fund) for row in fund_rows(book, funds))))
    made = sorted(entries(book.client), key=lambda entry: entry["id"])
    assert [entry["date"] for entry in made] == ["2026-03-02", "2026-03-09"]


KINDS = [
    *("SUSCR.POR TRASPASO I", "REEMB.POR TRASPASO I", "ALTA IIC SWITCH", "BAJA IIC SWITCH"),
    "REEMBOLSO FALSO",
]


@pytest.mark.parametrize("kind", KINDS)
def test_other_operations_can_t_be_confirmed_and_stay_open(book: Book, kind: str) -> None:
    cash_file(book, paid())
    funds = funds_file(book, BUY, operation(order="2", kind=kind, amount="100.00"))
    buy, other = fund_rows(book, funds)
    assert other["buy"] is None
    pair = {"pair_row_id": buy["buy"]["pair"]["row_id"]}
    choices = [transfer(buy, book.fund, **pair), transfer(other, book.fund)]
    assert confirm(book, funds, *choices).status_code == 422
    assert entries(book.client) == []  # all or none
    assert detail(book.client, funds)["to_review"] == 2
    done(confirm(book, funds, choices[0]))
    assert detail(book.client, funds)["to_review"] == 1


def test_a_buy_is_only_a_transfer_and_only_once(book: Book) -> None:
    funds = funds_file(book, BUY)
    [buy] = fund_rows(book, funds)
    expense = {"row_id": buy["id"], "template": "expense", "category_id": book.fees}
    assert confirm(book, funds, expense).status_code == 422
    done(confirm(book, funds, transfer(buy, book.fund)))
    assert confirm(book, funds, transfer(buy, book.fund)).status_code == 422
    one_buy(book)


def test_a_new_buy_in_a_closed_month_asks_and_linking_does_not(book: Book) -> None:
    linked, new = BUY, operation(order="2", amount="50.00")
    cash = cash_file(book, paid())
    done(confirm(book, cash, transfer(cash_rows(book, cash)[0], book.fund)))
    funds = funds_file(book, linked, new)
    close = book.client.put("/api/close", json={"through": "2026-03-31"})
    assert close.status_code == 200, close.text
    first, second = fund_rows(book, funds)
    pair = {"pair_entry_id": first["buy"]["pair"]["entry_id"]}
    done(confirm(book, funds, transfer(first, book.fund, **pair)))
    response = confirm(book, funds, transfer(second, book.fund))
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "closed_month"
    assert len(entries(book.client)) == 1
    done(confirm(book, funds, transfer(second, book.fund), confirm_closed="true"))


# 12. Transfers typed by hand, with no cash row
def typed(book: Book) -> dict[str, Any]:
    """The buy's transfer, typed by hand."""
    book.buy(book.fund, "2026-03-02", "300.00")
    return one_buy(book)


def offered(book: Book, funds: int) -> list[tuple[int | None, list[int | None]]]:
    """For each buy, the entry suggested and the entries offered."""
    buys = [row["buy"] for row in fund_rows(book, funds)]
    return [
        (buy["pair"] and buy["pair"]["entry_id"], [pair["entry_id"] for pair in buy["pairs"]])
        for buy in buys
    ]


def test_a_buy_links_to_a_transfer_typed_by_hand(book: Book) -> None:
    made = typed(book)
    funds = funds_file(book, BUY)
    [buy] = fund_rows(book, funds)
    pair = {
        "row_id": None,
        "entry_id": made["id"],
        "account_id": book.fund,
        "date": "2026-03-02",
        "label": None,
    }
    assert (buy["buy"]["pair"], buy["buy"]["pairs"]) == (pair, [pair])
    done(confirm(book, funds, transfer(buy, book.fund, pair_entry_id=made["id"])))
    assert one_buy(book) == made
    assert fund_rows(book, funds)[0]["entry_ids"] == [made["id"]]
    undo(book, funds)
    assert one_buy(book) == made


def test_confirming_alone_with_a_typed_transfer_asks_first(book: Book) -> None:
    made = typed(book)
    funds = funds_file(book, BUY)
    [buy] = fund_rows(book, funds)
    alone = transfer(buy, book.fund)
    asks_for_a_pair(confirm(book, funds, alone), buy)
    assert one_buy(book) == made
    assert fund_rows(book, funds)[0]["entry_ids"] == []
    done(confirm(book, funds, alone, confirm_alone="true"))
    assert len(entries(book.client)) == 2


@pytest.mark.parametrize(
    "change",
    [
        {"date": "2026-03-03"},
        {"date": "2026-03-04"},  # the settlement date
        {"amount": "300.01"},
        {"account_id": "second bank"},
        {"to_account_id": "other fund"},
        {"to_account_id": "second bank"},
        {"template": "expense"},
    ],
)
def test_another_typed_entry_is_not_offered(book: Book, change: dict[str, str]) -> None:
    accounts = {"second bank": book.account("Second bank"), "other fund": other_fund(book)}
    form: dict[str, Any] = {
        "template": "transfer",
        "date": "2026-03-02",
        "account_id": book.bank,
        "to_account_id": book.fund,
        "amount": "300.00",
    }
    form |= {key: accounts.get(value, value) for key, value in change.items()}
    if form["template"] == "expense":
        del form["to_account_id"]
        form["category_id"] = book.fees
    book.entry(**form)
    [made] = entries(book.client)
    funds = funds_file(book, BUY)
    assert offered(book, funds) == [(None, [])]
    [buy] = fund_rows(book, funds)
    pair = {"pair_entry_id": made["id"]}
    assert confirm(book, funds, transfer(buy, book.fund, **pair)).status_code == 422
    done(confirm(book, funds, transfer(buy, book.fund)))


def test_a_typed_transfer_another_buy_links_to_is_not_offered(book: Book) -> None:
    made = typed(book)
    first = funds_file(book, BUY)
    [buy] = fund_rows(book, first)
    done(confirm(book, first, transfer(buy, book.fund, pair_entry_id=made["id"])))
    assert offered(book, funds_file(book, operation(order="9"))) == [(None, [])]


def test_two_buys_and_one_typed_transfer_are_a_tie(book: Book) -> None:
    made = typed(book)
    funds = funds_file(book, BUY, operation(order="2"))
    assert offered(book, funds) == [(None, [made["id"]])] * 2
    first, second = fund_rows(book, funds)
    pair = {"pair_entry_id": made["id"]}
    both = [transfer(row, book.fund, **pair) for row in (first, second)]
    assert confirm(book, funds, *both).status_code == 422
    # One takes it, so the other is a second payment and nothing is asked.
    done(confirm(book, funds, both[0], transfer(second, book.fund)))
    assert len(entries(book.client)) == 2


def test_one_buy_and_two_typed_transfers_are_a_tie(book: Book) -> None:
    book.buy(book.fund, "2026-03-02", "300.00")
    book.buy(book.fund, "2026-03-02", "300.00")
    ids = sorted(entry["id"] for entry in entries(book.client))
    funds = funds_file(book, BUY)
    assert offered(book, funds) == [(None, ids)]
    [buy] = fund_rows(book, funds)
    done(confirm(book, funds, transfer(buy, book.fund, pair_entry_id=ids[1])))
    assert fund_rows(book, funds)[0]["entry_ids"] == [ids[1]]
    assert len(entries(book.client)) == 2


def test_a_transfer_whose_bank_text_names_the_fund_beats_a_typed_one(book: Book) -> None:
    made = typed(book)
    cash = cash_file(book, paid())
    done(confirm(book, cash, transfer(cash_rows(book, cash)[0], book.fund)))
    [other] = [entry["id"] for entry in entries(book.client) if entry["id"] != made["id"]]
    assert offered(book, funds_file(book, BUY)) == [(other, [other, made["id"]])]


def test_a_typed_transfer_is_suggested_before_its_open_cash_row(book: Book) -> None:
    made = typed(book)
    cash, funds = cash_file(book, paid()), funds_file(book, BUY)
    [sent], [buy] = cash_rows(book, cash), fund_rows(book, funds)
    assert buy["buy"]["pair"]["entry_id"] == made["id"]
    assert {pair["row_id"] for pair in buy["buy"]["pairs"]} == {None, sent["id"]}
    # The row alone would make a second entry for one payment.
    with_row = transfer(buy, book.fund, pair_row_id=sent["id"])
    asks_for_a_pair(confirm(book, funds, with_row), buy)
    assert one_buy(book) == made
    assert cash_rows(book, cash)[0]["entry_id"] is None
    done(confirm(book, funds, transfer(buy, book.fund, pair_entry_id=made["id"])))
    links_its_cash_row(book, cash, made)


def test_a_cash_row_can_still_be_a_second_payment(book: Book) -> None:
    typed(book)
    cash, funds = cash_file(book, paid()), funds_file(book, BUY)
    [sent], [buy] = cash_rows(book, cash), fund_rows(book, funds)
    with_row = transfer(buy, book.fund, pair_row_id=sent["id"])
    done(confirm(book, funds, with_row, confirm_alone="true"))
    assert len(entries(book.client)) == 2


def links_its_cash_row(book: Book, cash: int, made: dict[str, Any]) -> None:
    """The typed transfer is suggested for its cash row, and linking it adds no entry."""
    [sent] = cash_rows(book, cash)
    assert sent["suggestion"]["pair"]["entry_id"] == made["id"]
    done(confirm(book, cash, transfer(sent, book.fund, pair_entry_id=made["id"])))
    assert one_buy(book) == made
    assert cash_rows(book, cash)[0]["entry_id"] == made["id"]


def test_a_cash_file_imported_later_links_to_the_typed_transfer(book: Book) -> None:
    made = typed(book)
    funds = funds_file(book, BUY)
    [buy] = fund_rows(book, funds)
    done(confirm(book, funds, transfer(buy, book.fund, pair_entry_id=made["id"])))
    cash = cash_file(book, paid())
    links_its_cash_row(book, cash, made)
    undo(book, funds)
    undo(book, cash)
    assert one_buy(book) == made


def test_a_typed_transfer_its_cash_row_links_to_is_offered_once(book: Book) -> None:
    made = typed(book)
    links_its_cash_row(book, cash_file(book, paid()), made)
    assert offered(book, funds_file(book, BUY)) == [(made["id"], [made["id"]])]


def test_an_open_row_that_may_be_the_typed_transfer_s_is_not_suggested(book: Book) -> None:
    made = typed(book)
    sent = cash_rows(book, cash_file(book, paid()))[0]["id"]
    world, europe = fund_rows(book, funds_file(book, BUY, OTHER_BUY))
    assert world["buy"]["pair"]["entry_id"] == made["id"]
    assert europe["buy"]["pair"] is None
    assert [pair["row_id"] for pair in europe["buy"]["pairs"]] == [sent]


# Backup
def test_export_and_restore_keep_a_confirmed_buy_s_links(book: Book) -> None:
    paired_buy(book)
    before = export(book.client)
    [cash_item, funds_item] = before["imports"]
    assert (cash_item["rows"][0]["entry"], cash_item["rows"][0]["linked"]) == (0, True)
    assert funds_item["fund_rows"][0]["entries"] == [{"entry": 0, "linked": False}]
    assert restore(book.client, before).status_code == 204
    assert export(book.client) == before
    for batch in book.client.get("/api/imports").json():
        assert len(entries(book.client)) == 1
        undo(book, batch["id"])
    assert entries(book.client) == []


def test_export_and_restore_keep_a_typed_transfer_s_link(book: Book) -> None:
    made = typed(book)
    funds = funds_file(book, BUY)
    [buy] = fund_rows(book, funds)
    done(confirm(book, funds, transfer(buy, book.fund, pair_entry_id=made["id"])))
    before = export(book.client)
    assert before["imports"][0]["fund_rows"][0]["entries"] == [{"entry": 0, "linked": True}]
    assert restore(book.client, before).status_code == 204
    assert export(book.client) == before
    [batch] = book.client.get("/api/imports").json()
    undo(book, batch["id"])
    assert len(entries(book.client)) == 1
