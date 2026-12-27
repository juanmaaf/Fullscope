"""The Inversis funds operations reader (#204), on fake files (tests/fake_inversis_funds.py)."""

from datetime import date
from decimal import Decimal

import pytest

from fullscope.imports.inversis import INVERSIS
from fullscope.imports.inversis_funds import FundRow, Operation, read_funds
from fullscope.imports.profile import InvalidFile
from fullscope.imports.read import read
from tests import fake_inversis
from tests.fake_inversis_funds import HEADER, SUBHEADER, html, operation

NO_HEADER = "No two rows have the expected column names."


def refused(data: bytes) -> str:
    with pytest.raises(InvalidFile) as error:
        read_funds(data, "EUR")
    return str(error.value)


# 1. Every field
def test_a_row_reads_with_every_field_exact() -> None:
    assert read_funds(html([operation()]), "EUR") == [
        FundRow(
            operation_date=date(2026, 3, 2),
            settlement_date=date(2026, 3, 4),
            order_number="123456789",
            market="FONDOS EXTRANJEROS",
            kind="SUSCRIPCION",
            isin="IE0000000001",  # whole: mask() would take it for an IBAN
            fund="EXAMPLE GLOBAL INDEX FUND EUR ACC",
            units=Decimal("12.3456789"),
            currency="EUR",
            price=Decimal("24.30000000"),
            amount=Decimal("300.00"),
        )
    ]


def test_the_page_decodes_as_iso_8859_1() -> None:
    [row] = read_funds(html([operation(market="FONDOS ESPAÑOLES")]), "EUR")
    assert row.market == "FONDOS ESPAÑOLES"


# 2. Dates and order
def test_settlement_before_the_operation_keeps_both_dates() -> None:
    [row] = read_funds(html([operation("2026-03-04", settled="2026-03-02")]), "EUR")
    assert (row.operation_date, row.settlement_date) == (date(2026, 3, 4), date(2026, 3, 2))


def test_unsorted_rows_keep_the_file_order() -> None:
    days = ["2026-03-05", "2026-03-02", "2026-03-09"]
    rows = read_funds(html([operation(d, order=str(i)) for i, d in enumerate(days)]), "EUR")
    assert [row.operation_date.isoformat() for row in rows] == days


# 3. Operation types
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("SUSCRIPCION", Operation.BUY),
        ("SUSCR.POR TRASPASO I", Operation.TRANSFER_IN),
        ("REEMB.POR TRASPASO I", Operation.TRANSFER_OUT),
        ("ALTA IIC SWITCH", Operation.SWITCH_IN),
        ("BAJA IIC SWITCH", Operation.SWITCH_OUT),
        ("REEMBOLSO FALSO", None),  # kept, with its text, for the review to show
    ],
)
def test_operation_types(text: str, expected: Operation | None) -> None:
    [row] = read_funds(html([operation(kind=text)]), "EUR")
    assert (row.kind, row.operation) == (text, expected)


# 4. Bad cells name the row and column, never the content
@pytest.mark.parametrize(
    ("cell", "reason"),
    [
        ({"amount": "300.001"}, "column Importe neto: more than 2 decimals"),
        ({"amount": "-300.00"}, "column Importe neto: expected more than 0"),
        ({"amount": "0.00"}, "column Importe neto: expected more than 0"),
        ({"amount": "300,00"}, "column Importe neto: expected a number like -4.50"),
        ({"amount": ""}, "column Importe neto: expected a number like -4.50"),
        ({"units": "12.345678912"}, "column Títulos/NOMINAL: more than 8 decimals"),
        ({"units": "0"}, "column Títulos/NOMINAL: expected more than 0"),
        ({"price": "24.300000001"}, "column Precio Neto: more than 8 decimals"),
        ({"day": "2026-02-30"}, "column Fechas Operación: not a real date"),
        ({"day": "20260302"}, "column Fechas Operación: expected a yyyy-mm-dd date"),
        ({"settled": "02/03/2026"}, "column Fechas Liquidación: expected a yyyy-mm-dd date"),
        ({"currency": "USD"}, "column Divisa: not the account's currency, EUR"),
        ({"isin": "IE000000001"}, "column ISIN: expected 12 characters, such as IE00B0000001"),
        ({"order": ""}, "column Operación (número): expected 1 to 12 digits"),
        ({"order": "1234567890123"}, "column Operación (número): expected 1 to 12 digits"),
        ({"kind": ""}, "column Operación (tipo): expected text"),
        ({"fund": ""}, "column Valor: expected text"),
    ],
)
def test_a_bad_cell_is_refused_naming_row_and_column(cell: dict[str, str], reason: str) -> None:
    # Row 4: two header rows and a good row come first.
    assert refused(html([operation(), operation(**cell)])) == f"Row 4, {reason}"


def test_a_row_with_another_number_of_columns_is_refused() -> None:
    assert refused(html(["<tr><td>TOTAL</td><td>300.00</td></tr>"])) == "Row 3: expected 11 columns"


def test_a_file_with_only_the_header_has_no_movements() -> None:
    assert refused(html([])) == "The file has no movements."


# 5. Missing end tags never lose a row
@pytest.mark.parametrize("tags", [("</tr>",), ("</td>",), ("</td>", "</tr>")])
def test_rows_without_their_end_tags_are_all_read(tags: tuple[str, ...]) -> None:
    rows = [operation(order="1"), operation(order="2")]
    for tag in tags:
        rows = [row.replace(tag, "") for row in rows]
    assert [row.order_number for row in read_funds(html(rows), "EUR")] == ["1", "2"]


@pytest.mark.parametrize("rest", ["2026-03-04", "0.00</td></tr>", "</tr>"])
def test_a_file_cut_in_the_middle_of_a_row_is_refused(rest: str) -> None:
    # The second cut leaves 11 columns and an amount of 30.
    data = html([operation(), operation()])
    assert (
        refused(data[: data.rindex(rest.encode())]) == "Row 4: the file ends in the middle of a row"
    )


# 6. The header, and the wrong source
@pytest.mark.parametrize(
    "header", [HEADER, SUBHEADER, HEADER.replace("Divisa", "Moneda") + SUBHEADER, ""]
)
def test_a_header_that_is_not_exactly_the_two_rows_is_refused(header: str) -> None:
    assert refused(html([operation()], header=header)) == NO_HEADER


def test_the_cash_file_read_as_funds_is_refused() -> None:
    assert refused(fake_inversis.html([fake_inversis.movement()])) == NO_HEADER


def test_the_funds_file_read_as_cash_is_refused() -> None:
    with pytest.raises(InvalidFile):
        read(html([operation()]), INVERSIS)
