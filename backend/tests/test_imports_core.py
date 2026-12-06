"""Staging core (#134): exact minor units, row identity, the per-day balance check."""

from datetime import date
from decimal import Decimal

import pytest

from fullscope.balances.core import MAX_MINOR
from fullscope.imports.core import (
    InvalidImport,
    StagedRow,
    closing_balance,
    days_that_miss,
    row_hashes,
    to_minor,
)

EUR, JPY = 2, 0


def row(day: int, amount: int, balance: int, label: str = "SHOP", extra: str = "") -> StagedRow:
    on = date(2026, 3, day)
    return StagedRow(on, on, label, extra, amount, balance)


# 1-2. Amounts become minor units exactly, or are refused
@pytest.mark.parametrize(
    ("amount", "minor"),
    [("1234.56", 123456), ("-0.05", -5), ("1234.5", 123450), ("0", 0), ("1E+2", 10000)],
)
def test_amounts_become_minor_units_exactly(amount: str, minor: int) -> None:
    assert to_minor(Decimal(amount), EUR) == minor


def test_more_decimals_than_the_currency_is_refused_not_rounded() -> None:
    assert to_minor(Decimal("1234"), JPY) == 1234
    with pytest.raises(InvalidImport):
        to_minor(Decimal("0.5"), JPY)


def test_past_the_balance_limit_is_refused() -> None:
    assert to_minor(Decimal(MAX_MINOR).scaleb(-EUR), EUR) == MAX_MINOR
    with pytest.raises(InvalidImport):
        to_minor(Decimal(MAX_MINOR + 1).scaleb(-EUR), EUR)
    with pytest.raises(InvalidImport):
        to_minor(Decimal("1E+300"), EUR)


# 4-7. The per-day balance check, rows oldest first
def test_a_file_that_adds_up_has_no_misses() -> None:
    rows = [row(1, -500, 9500), row(1, 1000, 10500), row(3, -250, 10250)]
    assert days_that_miss(rows) == []


def test_same_day_rows_listed_out_of_order_are_no_miss() -> None:
    # Day 2 really ran +300 -> 10300, then -100 -> 10200; the bank lists them reversed.
    rows = [row(1, -500, 10000), row(2, -100, 10200), row(2, 300, 10300)]
    assert days_that_miss(rows) == []


def test_first_day_rows_listed_out_of_order_are_no_miss() -> None:
    # Opening 10000; really -100 -> 9900, then +300 -> 10200; listed reversed.
    assert days_that_miss([row(1, 300, 10200), row(1, -100, 9900)]) == []


def test_a_first_day_that_nets_to_zero_keeps_every_possible_closing() -> None:
    # Opening 10000; really +500 -> 10500, then -500 -> 10000. Listed reversed, both
    # 10000 and 10500 could be day 1's closing; only 10000 fits day 2.
    rows = [row(1, -500, 10000), row(1, 500, 10500), row(2, -1000, 9000)]
    assert days_that_miss(rows) == []
    assert days_that_miss([row(1, -500, 10000), row(1, 500, 10500), row(2, -1, 1)]) == [
        date(2026, 3, 2)
    ]


def test_one_wrong_day_is_listed_and_the_next_day_is_checked_on_its_own() -> None:
    rows = [
        row(1, -500, 9500),
        row(2, -100, 9000),  # 9500 - 100 = 9400, not 9000
        row(3, -200, 8800),  # adds up from its own row: 9000 - 200
    ]
    assert days_that_miss(rows) == [date(2026, 3, 2)]


def test_the_first_day_opens_from_its_first_row_and_quiet_days_are_fine() -> None:
    rows = [row(1, 100, 1100), row(1, 50, 1100), row(20, -5, 1095)]
    assert days_that_miss(rows) == [date(2026, 3, 1)]  # 1000 + 150 is not 1100
    assert days_that_miss([row(1, 100, 1100), row(20, -5, 1095)]) == []
    assert days_that_miss([]) == []


# 8-12. Identity: the hash of a row
def test_the_same_rows_give_the_same_hashes() -> None:
    rows = [row(1, -500, 9500), row(2, -100, 9400)]
    assert row_hashes(1, rows) == row_hashes(1, list(rows))
    assert len(set(row_hashes(1, rows))) == 2


def test_identical_rows_in_one_file_get_different_hashes_that_repeat() -> None:
    twins = [row(1, -100, 9900), row(1, -100, 9900)]
    first, second = row_hashes(1, twins)
    assert first != second
    assert row_hashes(1, twins) == [first, second]
    assert row_hashes(1, twins[:1]) == [first]


def test_the_account_is_part_of_the_hash() -> None:
    rows = [row(1, -100, 9900)]
    assert row_hashes(1, rows) != row_hashes(2, rows)


@pytest.mark.parametrize(
    "changed",
    [
        row(1, -100, 9900, extra="MORE"),
        row(1, -100, 9901),
        row(1, -101, 9900),
        row(1, -100, 9900, label="OTHER SHOP"),
        row(2, -100, 9900),
    ],
)
def test_any_field_changes_the_hash(changed: StagedRow) -> None:
    assert row_hashes(1, [row(1, -100, 9900)]) != row_hashes(1, [changed])


def test_spacing_in_text_does_not_change_the_hash() -> None:
    assert row_hashes(1, [row(1, -1, 1, label=" SHOP  ")]) == row_hashes(1, [row(1, -1, 1)])


# The closing balance (#135): the last day's single possible closing
def test_the_closing_balance_ignores_the_order_of_the_last_day() -> None:
    # Opening 1000; really -50 -> 950, then -20 -> 930; listed in reverse.
    assert closing_balance([row(1, -20, 930), row(1, -50, 950)]) == 930
    assert closing_balance([row(1, -500, 9500), row(2, -100, 9400)]) == 9400


def test_no_closing_balance_when_the_last_day_misses_or_is_ambiguous() -> None:
    assert closing_balance([row(1, -500, 9500), row(2, -100, 9000)]) is None  # a miss
    # A first and only day netting to zero: 10000 and 10500 both fit.
    assert closing_balance([row(1, -500, 10000), row(1, 500, 10500)]) is None
    assert closing_balance([]) is None
