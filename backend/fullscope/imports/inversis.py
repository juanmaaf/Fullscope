"""MyInvestor's cash account, exported from inversis.com (#178).

Cuentas > Corriente > Movimientos: an HTML table saved as .xls. Oldest first. Dates are
dd/mm/yyyy text; amounts are signed and balances unsigned, both Spanish text (+1.234,56).
An opening ("Saldo Inicio") and a closing ("Saldo Final") line carry a balance only.
The file has no currency column: the account's applies.
"""

import re

from fullscope.imports.load import html_table
from fullscope.imports.profile import Cells, Profile, Row

OPERATION_DATE, VALUE_DATE = "Fecha operación", "FECHA VALOR"
KIND, CONCEPT = "Tipo de operación", "Concepto"
AMOUNT, BALANCE = "Importe", "Saldo"  # "Importe": the second column under "Cargo/Abono"
_DATE = re.compile(r"\d{2}/\d{2}/\d{4}")


def _rows(cells: Cells) -> list[Row]:
    # The opening and closing lines carry their label ("Saldo Inicio") where a value date goes.
    if _DATE.fullmatch(cells.text(VALUE_DATE)) is None:
        return []
    return [
        Row(
            date=cells.dmy_date(OPERATION_DATE),
            value_date=cells.dmy_date(VALUE_DATE),
            label=cells.text(KIND),
            extra=cells.text(CONCEPT),
            amount=cells.spanish_number(AMOUNT),
            balance=cells.spanish_number(BALANCE),
        )
    ]


INVERSIS = Profile(
    load=html_table,
    columns=frozenset({OPERATION_DATE, VALUE_DATE, KIND, CONCEPT, AMOUNT, BALANCE}),
    currency_column=None,
    newest_first=False,
    rows=_rows,
)
