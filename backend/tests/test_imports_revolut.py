"""The Revolut statement reader (#179), on fake files (tests/fake_revolut.py). No real data."""

from datetime import date
from decimal import Decimal

import pytest

from fullscope.imports.core import StagedRow, days_that_miss, row_hashes, to_minor
from fullscope.imports.profile import InvalidFile, Row
from fullscope.imports.read import read
from fullscope.imports.revolut import REVOLUT
from tests.fake_revolut import csv, movement, reverted


def refused(data: bytes) -> InvalidFile:
    with pytest.raises(InvalidFile) as error:
        read(data, REVOLUT)
    return error.value


def staged(data: bytes) -> list[StagedRow]:
    return [
        StagedRow(
            row.date,
            row.value_date,
            row.label,
            row.extra,
            to_minor(row.amount, 2),
            to_minor(row.balance, 2),
        )
        for row in read(data, REVOLUT).rows
    ]


# 1. Fields, dates and numbers
def test_completed_is_the_date_and_started_the_value_date() -> None:
    statement = read(
        csv(
            [
                movement(
                    "2026-03-03 9:05:00",
                    started="2026-03-01 23:59:59",
                    description="Fake Shop",
                    amount="-4.50",
                    fee="0",
                    balance="95.50",
                )
            ]
        ),
        REVOLUT,
    )
    assert statement.currency == "EUR"
    assert statement.rows == [
        Row(
            date=date(2026, 3, 3),
            value_date=date(2026, 3, 1),
            label="Fake Shop",
            extra="CARD_PAYMENT",
            amount=Decimal("-4.50"),
            balance=Decimal("95.50"),
        )
    ]


@pytest.mark.parametrize(
    ("text", "exact"),
    [
        ("20", Decimal("20")),
        ("-4.50", Decimal("-4.50")),
        ("0.1", Decimal("0.1")),
        ("+3", Decimal("3")),
    ],
)
def test_numbers_with_or_without_decimals_read_exactly(text: str, exact: Decimal) -> None:
    [row] = read(csv([movement(amount=text)]), REVOLUT).rows
    assert row.amount == exact


def test_a_byte_order_mark_is_ignored() -> None:
    assert len(read(b"\xef\xbb\xbf" + csv([movement()]), REVOLUT).rows) == 1


# 2. Only completed rows
def test_reverted_and_pending_rows_are_skipped() -> None:
    rows = read(
        csv(
            [
                movement("2026-03-02 9:00:00", amount="-4.50", balance="95.50"),
                reverted(),
                movement("2026-03-04 9:00:00", state="PENDING", amount="-9.00", balance=""),
                movement("2026-03-05 9:00:00", amount="10", balance="105.50"),
            ]
        ),
        REVOLUT,
    ).rows
    assert [row.amount for row in rows] == [Decimal("-4.50"), Decimal("10")]


# 3. Fees
def test_a_fee_becomes_its_own_row_and_the_balances_chain() -> None:
    rows = staged(
        csv(
            [
                movement(
                    "2026-03-02 9:00:00",
                    kind="TOPUP",
                    description="Top-up",
                    amount="200",
                    balance="300.00",
                ),
                movement(
                    "2026-03-02 18:30:00",
                    kind="ATM",
                    description="Fake ATM",
                    amount="-150.00",
                    fee="1.50",
                    balance="148.50",
                ),
            ]
        )
    )
    assert [(r.label, r.extra, r.amount_minor, r.balance_minor) for r in rows] == [
        ("Top-up", "TOPUP", 20000, 30000),
        ("Fake ATM", "ATM", -15000, 15000),
        ("Fee", "Fake ATM", -150, 14850),
    ]
    assert days_that_miss(rows) == []


def test_a_fee_alone_is_one_row() -> None:
    rows = staged(
        csv(
            [
                movement("2026-03-02 9:00:00", amount="100", balance="100"),
                movement(
                    "2026-03-03 9:00:00",
                    kind="FEE",
                    description="Plan fee",
                    amount="0",
                    fee="7.99",
                    balance="92.01",
                ),
            ]
        )
    )
    assert [(r.label, r.extra, r.amount_minor, r.balance_minor) for r in rows[1:]] == [
        ("Fee", "Plan fee", -799, 9201)
    ]
    assert days_that_miss(rows) == []


# 4. Re-importing
def test_a_payment_and_its_fee_hash_apart_and_the_same_each_time() -> None:
    data = csv([movement(amount="-150.00", fee="1.50", balance="148.50")])
    hashes = row_hashes(1, staged(data))
    assert len(set(hashes)) == 2
    assert row_hashes(1, staged(data)) == hashes


# 5. Refused files
def test_another_product_is_refused_naming_row_and_column() -> None:
    error = refused(csv([movement(), movement(product="Savings")]))
    assert (error.row, error.column) == (3, "Product")


def test_a_header_in_another_language_gets_the_english_hint() -> None:
    spanish = (
        "Tipo,Producto,Fecha de inicio,Fecha de finalización,Descripción,"
        "Importe,Comisión,Divisa,Estado,Saldo"
    )
    assert "export the statement in English" in str(refused(csv([movement()], header=spanish)))


def test_a_binary_file_is_refused() -> None:
    assert "Not a CSV" in str(refused(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1\x00\xff\xfe"))


@pytest.mark.parametrize(
    ("line", "column"),
    [
        (movement(amount="-4.50 EUR"), "Amount"),
        (movement(completed="02/03/2026 9:05:00"), "Completed Date"),
        (movement(completed="2026-02-30 9:05:00"), "Completed Date"),
        (movement(currency="USD"), "Currency"),
    ],
)
def test_a_bad_cell_is_refused_naming_its_column(line: str, column: str) -> None:
    assert refused(csv([movement(), line])).column == column


def test_rows_out_of_completed_date_order_are_refused() -> None:
    assert refused(csv([movement("2026-03-05 9:00:00"), movement("2026-03-02 9:00:00")])).row == 3


# 6. Extra decimals
def test_an_amount_with_three_decimals_is_refused() -> None:
    assert refused(csv([movement(amount="-4.505")])).column == "Amount"
