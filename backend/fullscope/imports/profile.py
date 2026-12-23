"""What a source profile is, and what reading a file gives (ADR-0019).

Errors name the row and column, never a cell's content.
"""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from fullscope.imports.mask import mask

MAX_DECIMALS = 2
_DMY = re.compile(r"(\d{2})/(\d{2})/(\d{4})")
_ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_SPANISH_NUMBER = re.compile(r"[+-]?(\d{1,3}(\.\d{3})+|\d+)(,\d+)?")
_PLAIN_NUMBER = re.compile(r"[+-]?\d+(\.\d+)?")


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
    currency: str  # as the file gives it, "" when it has none; #134 compares it with the account's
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

    def code(self, column: str, pattern: str, expected: str) -> str:
        """The cell unmasked: only for a code, such as an ISIN, that `pattern` matches whole."""
        value = self._values[column]
        if not isinstance(value, str) or re.fullmatch(pattern, value.strip()) is None:
            raise self.error(column, expected)
        return value.strip()

    def number(self, column: str) -> Decimal | None:
        """The number cell as an exact Decimal, or None when empty (ADR-0004)."""
        value = self._values[column]
        if value == "":
            return None
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise self.error(column, "expected a number")
        return self._checked(column, Decimal(str(value)))

    def spanish_number(self, column: str) -> Decimal:
        """A number written as text the Spanish way: `+1.234,56`, `-0,12`, `12`."""
        text = self.text(column)
        if _SPANISH_NUMBER.fullmatch(text) is None:
            raise self.error(column, "expected a number like 1.234,56")
        return self._checked(column, Decimal(text.replace(".", "").replace(",", ".")))

    def plain_number(self, column: str, decimals: int = MAX_DECIMALS) -> Decimal:
        """A number written as text with a dot for decimals: `-4.50`, `20`, `0`."""
        text = self.text(column)
        if _PLAIN_NUMBER.fullmatch(text) is None:
            raise self.error(column, "expected a number like -4.50")
        return self._checked(column, Decimal(text), decimals)

    def dmy_date(self, column: str) -> date:
        """A dd/mm/yyyy text date."""
        match = _DMY.fullmatch(self.text(column))
        if match is None:
            raise self.error(column, "expected a dd/mm/yyyy date")
        day, month, year = (int(part) for part in match.groups())
        try:
            return date(year, month, day)
        except ValueError:
            raise self.error(column, "not a real date") from None

    def iso_date(self, column: str) -> date:
        """A yyyy-mm-dd text date."""
        text = self.text(column)
        if _ISO.fullmatch(text) is None:
            raise self.error(column, "expected a yyyy-mm-dd date")
        try:
            return date.fromisoformat(text)
        except ValueError:
            raise self.error(column, "not a real date") from None

    def _checked(self, column: str, number: Decimal, decimals: int = MAX_DECIMALS) -> Decimal:
        exponent = number.as_tuple().exponent
        if not isinstance(exponent, int):
            raise self.error(column, "expected a finite number")
        if exponent < -decimals:
            raise self.error(column, f"more than {decimals} decimals")
        return number


@dataclass(frozen=True)
class Profile:
    load: Callable[[bytes], Sequence[Sequence[object]]]  # a loader from load.py
    columns: frozenset[str]  # header names that identify the header row; all must be there
    currency_column: str | None  # None: the file has none, the account's applies
    newest_first: bool
    rows: Callable[[Cells], list[Row]]  # a file line's movements; [] for a line that isn't one
    no_header: str = "No row has the expected column names."
