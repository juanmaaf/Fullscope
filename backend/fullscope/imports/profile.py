"""What a source profile is, and what reading a file gives (ADR-0019).

Errors name the row and column, never a cell's content.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from fullscope.imports.mask import mask

MAX_DECIMALS = 2


@dataclass(frozen=True)
class Row:
    date: date  # operation date, the accounting date (ADR-0015)
    value_date: date
    label: str  # masked
    extra: str  # masked; "" when empty
    amount: Decimal  # signed: positive is money in
    balance: Decimal  # running balance after this row, as the file gives it


@dataclass(frozen=True)
class Statement:
    currency: str  # as the file gives it; #134 compares it with the account's
    rows: list[Row]  # oldest first


class InvalidFile(Exception):
    def __init__(self, reason: str, row: int | None = None, column: str | None = None) -> None:
        where = ", ".join(
            part for part in (row and f"Row {row}", column and f"column {column}") if part
        )
        super().__init__(f"{where}: {reason}" if where else reason)
        self.reason, self.row, self.column = reason, row, column


class Cells:
    """One row of a file, read by column name. `row` is the spreadsheet's row number."""

    def __init__(self, row: int, values: dict[str, object]) -> None:
        self.row, self._values = row, values

    def error(self, column: str, reason: str) -> InvalidFile:
        return InvalidFile(reason, self.row, column)

    def text(self, column: str) -> str:
        """The cell as masked text; a number cell is read as its digits."""
        value = self._values[column]
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        if isinstance(value, bool) or not isinstance(value, str | int | float):
            raise self.error(column, "expected text")
        return mask(str(value).strip())

    def number(self, column: str) -> Decimal | None:
        """The number cell as an exact Decimal, or None when empty (ADR-0004)."""
        value = self._values[column]
        if value == "":
            return None
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise self.error(column, "expected a number")
        number = Decimal(str(value))
        exponent = number.as_tuple().exponent
        if not isinstance(exponent, int):
            raise self.error(column, "expected a finite number")
        if exponent < -MAX_DECIMALS:
            raise self.error(column, f"more than {MAX_DECIMALS} decimals")
        return number


@dataclass(frozen=True)
class Profile:
    columns: frozenset[str]  # header names that identify the header row; all must be there
    currency_column: str
    newest_first: bool
    row: Callable[[Cells], Row]
