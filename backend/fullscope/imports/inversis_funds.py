"""MyInvestor's funds operations, exported from inversis.com (#204).

An HTML table saved as .xls, in any date order. Dates are yyyy-mm-dd; numbers use a dot for
decimals. Amounts are always positive: the operation type gives the direction. There is no
running balance, so read.py doesn't fit.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from fullscope.accounts.core import ISIN_PATTERN
from fullscope.imports.load import html_table
from fullscope.imports.profile import Cells, InvalidFile

# Names for error messages: the file calls three columns "Operación".
OPERATION_DATE, SETTLEMENT_DATE = "Fechas Operación", "Fechas Liquidación"
ORDER, MARKET, KIND = "Operación (número)", "Mercado", "Operación (tipo)"
ISIN, FUND, UNITS = "ISIN", "Valor", "Títulos/NOMINAL"
CURRENCY, PRICE, AMOUNT = "Divisa", "Precio Neto", "Importe neto"
# Columns go by position, so both header rows must match exactly. "Fechas" spans two columns.
_COLUMNS = [
    *(OPERATION_DATE, SETTLEMENT_DATE, ORDER, MARKET, KIND),
    *(ISIN, FUND, UNITS, CURRENCY, PRICE, AMOUNT),
]
_HEADER = [
    *("Fechas", "", "Operación", "Mercado", "Operación"),
    *("ISIN", "Valor", "Títulos/NOMINAL", "Divisa", "Precio Neto", "Importe neto"),
]
_SUBHEADER = ["Operación", "Liquidación"]


class Operation(StrEnum):
    BUY = "SUSCRIPCION"
    TRANSFER_IN = "SUSCR.POR TRASPASO I"
    TRANSFER_OUT = "REEMB.POR TRASPASO I"
    SWITCH_IN = "ALTA IIC SWITCH"
    SWITCH_OUT = "BAJA IIC SWITCH"


def operation_of(kind: str) -> Operation | None:
    """None: a type this reader doesn't know, kept for the user to see."""
    return Operation(kind) if kind in Operation else None


@dataclass(frozen=True)
class FundRow:
    operation_date: date
    settlement_date: date  # can come before the operation date
    order_number: str
    market: str
    kind: str  # the operation type as the file writes it
    isin: str
    fund: str
    units: Decimal
    currency: str
    price: Decimal
    amount: Decimal  # always positive

    @property
    def operation(self) -> Operation | None:
        return operation_of(self.kind)


def read_funds(data: bytes, currency: str) -> list[FundRow]:
    """The file's rows, in its order. Every row must be in `currency`, the cash account's."""
    sheet = html_table(data)
    start = next((i + 2 for i in range(len(sheet) - 1) if _is_header(sheet[i], sheet[i + 1])), None)
    if start is None:
        raise InvalidFile("No two rows have the expected column names.")
    rows: list[FundRow] = []
    orders: set[str] = set()
    for number, values in enumerate(sheet[start:], start=start + 1):
        if all(value == "" for value in values):
            continue
        if len(values) != len(_COLUMNS):
            raise InvalidFile(f"expected {len(_COLUMNS)} columns", number)
        cells = Cells(number, dict(zip(_COLUMNS, values, strict=True)))
        row = _row(cells, currency)
        if row.order_number in orders:  # it identifies the row (ADR-0025)
            raise cells.error(ORDER, "repeated in the file")
        orders.add(row.order_number)
        rows.append(row)
    if not rows:
        raise InvalidFile("The file has no movements.")
    return rows


def _is_header(first: list[str], second: list[str]) -> bool:
    # The second row may or may not have empty cells under the other columns.
    return first == _HEADER and second[:2] == _SUBHEADER and not any(second[2:])


def _row(cells: Cells, currency: str) -> FundRow:
    if cells.text(CURRENCY) != currency:
        raise cells.error(CURRENCY, f"not the account's currency, {currency}")
    return FundRow(
        operation_date=cells.iso_date(OPERATION_DATE),
        settlement_date=cells.iso_date(SETTLEMENT_DATE),
        order_number=cells.code(ORDER, r"[0-9]{1,12}", "expected 1 to 12 digits"),
        market=cells.text(MARKET),
        kind=_filled(cells, KIND),
        isin=cells.code(ISIN, ISIN_PATTERN, "expected 12 characters, such as IE00B0000001"),
        fund=_filled(cells, FUND),
        units=_positive(cells, UNITS, 7),
        currency=currency,
        price=cells.plain_number(PRICE, 8),
        amount=_positive(cells, AMOUNT, 2),
    )


def _filled(cells: Cells, column: str) -> str:
    text = cells.text(column)
    if not text:
        raise cells.error(column, "expected text")
    return text


def _positive(cells: Cells, column: str, decimals: int) -> Decimal:
    number = cells.plain_number(column, decimals)
    if number <= 0:
        raise cells.error(column, "expected more than 0")
    return number
