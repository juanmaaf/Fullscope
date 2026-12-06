"""CaixaBank's detailed period export (.xls), chosen in #133.

A title line, a blank line, then the header. Newest first. Dates are dd/mm/yyyy text;
amounts and balances are unsigned numbers, each split into two columns.
The account number, office, references and concept codes are not read.
"""

import re
from datetime import date
from decimal import Decimal

from fullscope.imports.profile import Cells, Profile, Row

OPERATION_DATE, VALUE_DATE = "F. Operación", "F. Valor"
INCOME, EXPENSE = "Ingreso (+)", "Gasto (-)"
BALANCE_PLUS, BALANCE_MINUS = "Saldo (+)", "Saldo (-)"
CURRENCY = "Divisa"
CONCEPTS = tuple(f"Concepto complementario {n}" for n in range(1, 11))

_DATE = re.compile(r"(\d{2})/(\d{2})/(\d{4})")


def _date(cells: Cells, column: str) -> date:
    match = _DATE.fullmatch(cells.text(column))
    if match is None:
        raise cells.error(column, "expected a dd/mm/yyyy date")
    day, month, year = (int(part) for part in match.groups())
    try:
        return date(year, month, day)
    except ValueError:
        raise cells.error(column, "not a real date") from None


def _signed(cells: Cells, plus: str, minus: str) -> Decimal:
    """Exactly one of the two columns is filled; the minus one becomes negative."""
    positive, negative = cells.number(plus), cells.number(minus)
    if positive is not None and negative is None:
        column, value = plus, positive
    elif negative is not None and positive is None:
        column, value = minus, negative
    else:
        raise cells.error(plus, f"fill exactly one of {plus} and {minus}")
    if value < 0:
        raise cells.error(column, "expected a number without sign")
    return value if column == plus else -value


def _row(cells: Cells) -> Row:
    return Row(
        date=_date(cells, OPERATION_DATE),
        value_date=_date(cells, VALUE_DATE),
        label=cells.text(CONCEPTS[0]),
        extra=" · ".join(text for column in CONCEPTS[1:] if (text := cells.text(column))),
        amount=_signed(cells, INCOME, EXPENSE),
        balance=_signed(cells, BALANCE_PLUS, BALANCE_MINUS),
    )


CAIXABANK = Profile(
    columns=frozenset(
        {OPERATION_DATE, VALUE_DATE, INCOME, EXPENSE, BALANCE_PLUS, BALANCE_MINUS, CURRENCY}
        | set(CONCEPTS)
    ),
    currency_column=CURRENCY,
    newest_first=True,
    row=_row,
)
