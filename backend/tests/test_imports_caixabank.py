"""The CaixaBank reader (#133), on fake files written here. No real data."""

from datetime import date
from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import Workbook

from fullscope.imports.caixabank import CAIXABANK
from fullscope.imports.profile import InvalidFile, Row
from fullscope.imports.read import read

HEADER = [
    "Número de cuenta",
    "Oficina",
    "Divisa",
    "F. Operación",
    "F. Valor",
    "Ingreso (+)",
    "Gasto (-)",
    "Saldo (+)",
    "Saldo (-)",
    "Concepto común",
    "Concepto propio",
    "Referencia 1",
    "Referencia 2",
    *(f"Concepto complementario {n}" for n in range(1, 11)),
]
FAKE_ACCOUNT = "ES0000000000001234567890"


def movement(
    day: object = "15/03/2026",
    *,
    value_day: object = "15/03/2026",
    income: object = None,
    expense: object = None,
    balance: object = 100,
    balance_minus: object = None,
    currency: str = "EUR",
    label: object = "COMPRA SUPERMERCADO FALSO",
    extra: tuple[str, ...] = (),
) -> list[object]:
    if income is None and expense is None:
        expense = 10
    concepts = [label, *extra] + [None] * (9 - len(extra))
    return [
        FAKE_ACCOUNT,
        "0001",
        currency,
        day,
        value_day,
        income,
        expense,
        balance,
        balance_minus,
        "12",
        "345",
        "REF0001",
        None,
        *concepts,
    ]


def xlsx(rows: list[list[object]], *, title: bool = True) -> bytes:
    """A fake export: a title line, a blank line, the header, then the rows.

    The real export is .xls; python-calamine reads both the same way, and these tests
    need a writer, which only exists for .xlsx (openpyxl, dev only).
    """
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    if title:
        sheet.append(["Movimientos de la cuenta"])
        sheet.append([])
    sheet.append(HEADER)
    for row in rows:
        sheet.append(row)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def rows_of(*movements: list[object]) -> list[Row]:
    return read(xlsx(list(movements)), CAIXABANK).rows


def refused(data: bytes) -> InvalidFile:
    with pytest.raises(InvalidFile) as error:
        read(data, CAIXABANK)
    return error.value


# 1. Header found by its names
def test_header_found_below_title_and_blank_line() -> None:
    statement = read(xlsx([movement("02/03/2026"), movement("01/03/2026")]), CAIXABANK)
    assert statement.currency == "EUR"
    assert [r.date for r in statement.rows] == [date(2026, 3, 1), date(2026, 3, 2)]


def test_header_found_on_the_first_line_too() -> None:
    assert len(read(xlsx([movement()], title=False), CAIXABANK).rows) == 1


def test_a_row_reads_every_field() -> None:
    [row] = rows_of(
        movement(
            "15/03/2026",
            value_day="16/03/2026",
            income=1234.56,
            balance=2000,
            label="TRANSFERENCIA FALSA",
            extra=("NOMINA", "", "MARZO"),
        )
    )
    assert row == Row(
        date=date(2026, 3, 15),
        value_date=date(2026, 3, 16),
        label="TRANSFERENCIA FALSA",
        extra="NOMINA · MARZO",
        amount=Decimal("1234.56"),
        balance=Decimal("2000"),
    )


# 2. Amounts
@pytest.mark.parametrize(
    ("cell", "exact"),
    [(1234.56, "1234.56"), (0.05, "0.05"), (1234.5, "1234.5"), (0, "0"), (7, "7")],
)
def test_amounts_read_exactly(cell: float, exact: str) -> None:
    [row] = rows_of(movement(income=cell))
    assert row.amount == Decimal(exact)


def test_an_expense_becomes_negative() -> None:
    [row] = rows_of(movement(expense=12.5))
    assert row.amount == Decimal("-12.5")


@pytest.mark.parametrize(
    ("column", "fake"),
    [
        ("Ingreso (+)", movement(income=1.005)),
        ("Gasto (-)", movement(expense=1.005)),
        ("Saldo (+)", movement(balance=1.005)),
        ("Saldo (-)", movement(balance=None, balance_minus=1.005)),
    ],
)
def test_three_decimals_are_refused(column: str, fake: list[object]) -> None:
    error = refused(xlsx([fake]))
    assert (error.row, error.column) == (4, column)


def test_text_in_an_amount_column_is_refused() -> None:
    error = refused(xlsx([movement(expense="12,50")]))
    assert (error.row, error.column) == (4, "Gasto (-)")


def test_a_signed_amount_is_refused() -> None:
    error = refused(xlsx([movement(expense=-12.5)]))
    assert (error.row, error.column) == (4, "Gasto (-)")


# 3. One of each pair
@pytest.mark.parametrize(
    "fields",
    [
        {"income": 5, "expense": 5},
        {"income": "", "expense": ""},
        {"balance": 5, "balance_minus": 5},
        {"balance": None, "balance_minus": None},
    ],
)
def test_both_or_neither_of_a_pair_is_refused(fields: dict[str, object]) -> None:
    error = refused(xlsx([movement(**fields)]))  # pyright: ignore[reportArgumentType]
    assert error.row == 4
    assert error.column in ("Ingreso (+)", "Saldo (+)")


# 4. Dates
def test_29_february_in_a_leap_year_is_read() -> None:
    [row] = rows_of(movement("29/02/2028", value_day="01/03/2028"))
    assert (row.date, row.value_date) == (date(2028, 2, 29), date(2028, 3, 1))


@pytest.mark.parametrize("cell", ["31/02/2026", "29/02/2026", "", "2026-03-15", "1/3/2026"])
def test_a_wrong_date_is_refused(cell: str) -> None:
    error = refused(xlsx([movement(cell)]))
    assert (error.row, error.column) == (4, "F. Operación")


def test_a_date_cell_is_refused() -> None:
    error = refused(xlsx([movement(value_day=date(2026, 3, 15))]))
    assert (error.row, error.column) == (4, "F. Valor")


# 5. Order
def test_newest_first_comes_back_oldest_first_keeping_same_day_order() -> None:
    rows = rows_of(
        movement("03/03/2026", expense=3, balance=94, label="C"),
        movement("02/03/2026", expense=2, balance=97, label="B2"),
        movement("02/03/2026", expense=1, balance=99, label="B1"),
        movement("01/03/2026", income=100, balance=100, label="A"),
    )
    assert [r.label for r in rows] == ["A", "B1", "B2", "C"]
    assert [r.balance for r in rows] == [100, 99, 97, 94]


def test_rows_out_of_date_order_are_refused() -> None:
    error = refused(xlsx([movement("01/03/2026"), movement("02/03/2026")]))
    assert (error.row, error.column) == (5, None)


def test_empty_rows_are_skipped() -> None:
    assert len(rows_of(movement("02/03/2026"), [], movement("01/03/2026"))) == 2


# 6. Balances as given
def test_balance_is_read_as_given_and_saldo_minus_is_negative() -> None:
    rows = rows_of(
        movement("02/03/2026", expense=50, balance=None, balance_minus=30.25),
        movement("01/03/2026", expense=5, balance=999.99),  # not checked here (#134)
    )
    assert [r.balance for r in rows] == [Decimal("999.99"), Decimal("-30.25")]


# 7. Masking. The IBANs are the published ISO 13616 examples, with valid check digits.
@pytest.mark.parametrize(
    ("text", "masked"),
    [
        ("TRANSF A ES9121000418450200051332", "TRANSF A ****1332"),
        ("TRANSF A ES91 2100 0418 4502 0005 1332 FIN PAGO", "TRANSF A ****1332 FIN PAGO"),
        ("TRANSF A ES91-2100-0418-4502-0005-1332", "TRANSF A ****1332"),
        ("TRANSF A ES91 2100 0418 45 0200051332", "TRANSF A ****1332"),
        ("TRANSF ES91 2100 0418 4502 0005 1332 2026", "TRANSF ****1332 2026"),
        ("TRANSF A ES00 0000 0000 0012 3456 7890", "TRANSF A ****7890"),  # bad check digits
        ("CTA 2100 0418 45 0200051332", "CTA ****1332"),
        ("CTA 21000418450200051332", "CTA ****1332"),
        ("TO GB29 NWBK 6016 1331 9268 19", "TO ****6819"),
        ("TO NL91ABNA0417164300 PAGO", "TO ****4300 PAGO"),
        ("TARJ 4000000000001234 COMPRA", "TARJ ****1234 COMPRA"),
        ("TARJ 4000 0000 0000 1234", "TARJ ****1234"),
        ("TARJ 4000-0000-0000-1234", "TARJ ****1234"),
        ("CTA 2100 0418 4502 0005 1332", "CTA ****1332"),
        ("TARJ 4000 0000 0000 1234 2026", "TARJ ****2026"),  # five groups: masked whole
        ("TARJ 4000 0000 0000 1234 IMPORTE 2026", "TARJ ****1234 IMPORTE 2026"),
        ("REF 12345 PAGO", "REF 12345 PAGO"),
        ("TARJ ****1234 YA OCULTA", "TARJ ****1234 YA OCULTA"),
        ("COMPRA SUPERMERCADO ABCD 1234 PAGO", "COMPRA SUPERMERCADO ABCD 1234 PAGO"),
        ("AB12 CASA PISO", "AB12 CASA PISO"),
        ("RECIBO 15/03/2026 IMPORTE 1234,56", "RECIBO 15/03/2026 IMPORTE 1234,56"),
    ],
)
def test_iban_and_card_numbers_are_masked(text: str, masked: str) -> None:
    [row] = rows_of(movement(label=text, extra=(text,)))
    assert (row.label, row.extra) == (masked, masked)


def test_the_account_number_never_reaches_a_row() -> None:
    [row] = rows_of(movement())
    assert FAKE_ACCOUNT not in repr(row)
    assert "1234567890" not in repr(row)


# 8. Wrong files; messages carry no cell content
def test_mixed_currencies_are_refused() -> None:
    error = refused(xlsx([movement("02/03/2026"), movement("01/03/2026", currency="USD")]))
    assert (error.row, error.column) == (5, "Divisa")


def test_a_missing_header_column_is_refused() -> None:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.append([name for name in HEADER if name != "Saldo (-)"])
    buffer = BytesIO()
    workbook.save(buffer)
    assert refused(buffer.getvalue()).row is None


def test_an_empty_sheet_is_refused() -> None:
    workbook = Workbook()
    buffer = BytesIO()
    workbook.save(buffer)
    assert refused(buffer.getvalue()).row is None


def test_a_header_without_movements_is_refused() -> None:
    assert refused(xlsx([])).row is None


@pytest.mark.parametrize("data", [b"", b"not a spreadsheet", b"Fecha;Importe\n"])
def test_a_file_that_is_not_a_spreadsheet_is_refused(data: bytes) -> None:
    assert refused(data).row is None


def test_messages_name_row_and_column_never_the_content() -> None:
    error = refused(xlsx([movement(expense="SECRETO 99,99")]))
    assert str(error) == "Row 4, column Gasto (-): expected a number"
    assert "SECRETO" not in str(error)
