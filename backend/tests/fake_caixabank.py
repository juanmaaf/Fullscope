"""Fake CaixaBank exports for tests (#133). Generated data only, never real."""

from io import BytesIO

from openpyxl import Workbook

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
