"""The Inversis cash account reader (#178), on fake files (tests/fake_inversis.py). No real data."""

from datetime import date
from decimal import Decimal

import pytest

from fullscope.imports.caixabank import CAIXABANK
from fullscope.imports.inversis import INVERSIS
from fullscope.imports.load import html_table
from fullscope.imports.profile import InvalidFile, Row
from fullscope.imports.read import read
from tests.fake_caixabank import movement as caixabank_movement
from tests.fake_caixabank import xlsx
from tests.fake_inversis import html, movement


def refused(data: bytes) -> InvalidFile:
    with pytest.raises(InvalidFile) as error:
        read(data, INVERSIS)
    return error.value


# 1. Every field, oldest first
def test_rows_read_oldest_first_with_every_field() -> None:
    statement = read(
        html(
            [
                movement(
                    "02/03/2026",
                    value_day="01/03/2026",
                    kind="SUSCRIPCION IIC",
                    concept="FONDO FALSO",
                    amount="-2.500,00",
                    balance="7.500,00",
                ),
                movement("03/03/2026", kind="INTERESES S/F", amount="+0,12", balance="7.500,12"),
            ],
            opening=("01/03/2026", "10.000,00"),
        ),
        INVERSIS,
    )
    first, second = statement.rows
    assert first == Row(
        date=date(2026, 3, 2),
        value_date=date(2026, 3, 1),  # the value date can come before the operation's
        label="SUSCRIPCION IIC",
        extra="FONDO FALSO",
        amount=Decimal("-2500.00"),
        balance=Decimal("7500.00"),
    )
    assert (second.date, second.amount, second.balance) == (
        date(2026, 3, 3),
        Decimal("0.12"),
        Decimal("7500.12"),
    )


@pytest.mark.parametrize(
    ("text", "exact"),
    [
        ("+2.500,00", Decimal("2500.00")),
        ("-0,12", Decimal("-0.12")),
        ("+1.234.567,89", Decimal("1234567.89")),
        ("12", Decimal("12")),
        ("-12,5", Decimal("-12.5")),
    ],
)
def test_spanish_amounts_read_exactly(text: str, exact: Decimal) -> None:
    [row] = read(html([movement(amount=text)]), INVERSIS).rows
    assert row.amount == exact


# 2. Opening and closing balance lines
def test_opening_and_closing_balance_lines_are_not_movements() -> None:
    rows = read(html([movement("02/03/2026"), movement("05/03/2026")]), INVERSIS).rows
    assert [row.date for row in rows] == [date(2026, 3, 2), date(2026, 3, 5)]


def test_a_movement_with_no_type_is_still_read() -> None:
    rows = read(html([movement("02/03/2026", kind=""), movement("03/03/2026")]), INVERSIS).rows
    assert [(row.date, row.label) for row in rows] == [
        (date(2026, 3, 2), ""),
        (date(2026, 3, 3), "TRANSFERENCIA FALSA"),
    ]


def test_an_impossible_value_date_is_refused_not_skipped() -> None:
    error = refused(html([movement("02/03/2026", value_day="31/02/2026")]))
    assert str(error) == "Row 3, column FECHA VALOR: not a real date"


def test_a_file_with_only_balance_lines_has_no_movements() -> None:
    assert str(refused(html([]))) == "The file has no movements."


# 3. No currency column: the account's applies
def test_the_statement_has_no_currency() -> None:
    assert read(html([movement()]), INVERSIS).currency == ""


# 4. Bad cells name the row and column, never the content
@pytest.mark.parametrize(
    ("cell", "reason"),
    [
        ({"amount": "+10,001"}, "Row 3, column Importe: more than 2 decimals"),
        ({"amount": "10,00 EUR"}, "Row 3, column Importe: expected a number like 1.234,56"),
        ({"amount": "1.00,00"}, "Row 3, column Importe: expected a number like 1.234,56"),
        ({"balance": ""}, "Row 3, column Saldo: expected a number like 1.234,56"),
        (
            {"day": "2026-03-02", "value_day": "02/03/2026"},
            "Row 3, column Fecha operación: expected a dd/mm/yyyy date",
        ),
        ({"day": "31/02/2026"}, "Row 3, column Fecha operación: not a real date"),
    ],
)
def test_a_bad_cell_is_refused_naming_row_and_column(cell: dict[str, str], reason: str) -> None:
    assert str(refused(html([movement(**cell)]))) == reason


def test_rows_out_of_date_order_are_refused() -> None:
    error = refused(html([movement("05/03/2026"), movement("02/03/2026")]))
    assert str(error) == "Row 4: rows are not in date order"


# 5. ISO-8859-1 and the page around the table
def test_the_page_decodes_as_iso_8859_1_and_splits_the_two_column_header() -> None:
    header = next(row for row in html_table(html([])) if "Saldo" in row)
    assert header == [
        "Fecha operación",
        "FECHA VALOR",
        "Tipo de operación",
        "Concepto",
        "Cargo/Abono",
        "Importe",
        "Saldo",
    ]


def test_a_spanning_cell_fills_its_first_column() -> None:
    opening = html_table(html([]))[1]
    assert opening == ["01/03/2026", "Saldo Inicio", "", "", "", "", "100,00"]


# 6. Limits on colspan: a tiny file must not fill the memory
@pytest.mark.parametrize("span", ["100000", "²", "0", "101"])
def test_a_colspan_that_is_not_1_to_100_is_refused(span: str) -> None:
    page = f'<table><tr></tr><tr><td colspan="{span}">x</td></tr></table>'
    assert str(refused(page.encode("iso-8859-1"))) == "Row 2: expected 1 to 100 columns"


def test_cells_that_add_up_to_more_than_100_columns_are_refused() -> None:
    cell = b'<td colspan="50">x</td>'
    assert len(html_table(b"<tr>" + cell * 2 + b"</tr>")[0]) == 100
    assert str(refused(b"<tr>" + cell * 3 + b"</tr>")) == "Row 1: expected 1 to 100 columns"


# 7. The wrong source
def test_a_caixabank_file_read_as_inversis_is_refused() -> None:
    error = refused(xlsx([caixabank_movement()]))
    assert str(error) == "No row has the expected column names."


def test_an_inversis_file_read_as_caixabank_is_refused() -> None:
    with pytest.raises(InvalidFile) as error:
        read(html([movement()]), CAIXABANK)
    assert str(error.value) == "Not a spreadsheet this reader understands."
