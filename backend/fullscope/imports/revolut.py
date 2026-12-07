"""Revolut's account statement in English, as a CSV from the app or the web (#179).

Oldest first by Completed Date, which is the accounting date; the running balance follows it
and counts the fee: balance = previous + Amount - Fee. Numbers are dot-decimal text with or
without decimals (`20`, `-4.50`); times may lack a leading zero (`9:05:00`).
Only completed rows moved money; reverted and pending ones have no balance and are skipped.
"""

import re
from datetime import date

from fullscope.imports.load import csv_rows
from fullscope.imports.profile import Cells, Profile, Row

KIND, PRODUCT, STARTED, COMPLETED = "Type", "Product", "Started Date", "Completed Date"
DESCRIPTION, AMOUNT, FEE, CURRENCY = "Description", "Amount", "Fee", "Currency"
STATE, BALANCE = "State", "Balance"
FEE_LABEL = "Fee"  # a built-in rule suggests Bank fees for it
_DATE_TIME = re.compile(r"(\d{4})-(\d{2})-(\d{2}) \d{1,2}:\d{2}:\d{2}")


def _day(cells: Cells, column: str) -> date:
    match = _DATE_TIME.fullmatch(cells.text(column))
    if match is None:
        raise cells.error(column, "expected a date like 2026-03-05 9:05:00")
    try:
        return date(*(int(part) for part in match.groups()))
    except ValueError:
        raise cells.error(column, "not a real date") from None


def _rows(cells: Cells) -> list[Row]:
    """A row with a fee becomes two: the payment, then the fee with the file's balance.

    A fee alone (Amount 0, e.g. a plan's monthly fee) is one row: a row of 0 can't be confirmed.
    """
    if cells.text(STATE) != "COMPLETED":
        return []
    if cells.text(PRODUCT) != "Current":
        raise cells.error(PRODUCT, "only the current account is read, not savings or others")
    day, value_day = _day(cells, COMPLETED), _day(cells, STARTED)
    description, amount = cells.text(DESCRIPTION), cells.plain_number(AMOUNT)
    fee, balance = cells.plain_number(FEE), cells.plain_number(BALANCE)
    payment = Row(day, value_day, description, cells.text(KIND), amount, balance + fee)
    if not fee:
        return [payment]
    fee_row = Row(day, value_day, FEE_LABEL, description, -fee, balance)
    return [payment, fee_row] if amount else [fee_row]


REVOLUT = Profile(
    load=csv_rows,
    columns=frozenset(
        {KIND, PRODUCT, STARTED, COMPLETED, DESCRIPTION, AMOUNT, FEE, CURRENCY, STATE, BALANCE}
    ),
    currency_column=CURRENCY,
    newest_first=False,
    rows=_rows,
    no_header="No row has Revolut's column names: export the statement in English.",
)
