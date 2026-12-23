"""Turn a file's bytes into rows of cells, for read.py. Empty cells are "".

Each source's export comes in one of these shapes; its profile names the loader.
"""

import csv
import re
from collections.abc import Sequence
from html.parser import HTMLParser
from io import BytesIO, StringIO

from python_calamine import CalamineError, CalamineWorkbook

from fullscope.imports.profile import InvalidFile

Rows = Sequence[Sequence[object]]
MAX_COLUMNS = 100  # of an HTML table row; a huge colspan would fill the memory


def spreadsheet(data: bytes) -> Rows:
    """The first sheet's cells (.xls, .xlsx, .ods)."""
    try:
        workbook = CalamineWorkbook.from_filelike(BytesIO(data))
        # Keep leading empty rows so row numbers match the spreadsheet's.
        return list(workbook.get_sheet_by_index(0).to_python(skip_empty_area=False))
    except CalamineError:
        raise InvalidFile("Not a spreadsheet this reader understands.") from None


class _Table(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._lines: list[str] | None = None  # the open cell's text, split at <br>
        self._span = 1

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self._end_row()  # HTML allows leaving out </td> and </tr>
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._end_cell()
            self._lines = [""]
            span = dict(attrs).get("colspan") or "1"
            if re.fullmatch(r"[1-9][0-9]{0,2}", span) is None:
                raise self._too_wide()
            self._span = int(span)
        elif tag == "br" and self._lines is not None:
            self._lines.append("")

    def handle_data(self, data: str) -> None:
        if self._lines is not None:
            self._lines[-1] += data

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th"):
            self._end_cell()
        elif tag in ("tr", "table"):
            self._end_row()

    def close(self) -> None:
        super().close()
        if self._row is not None:  # its last cell may be cut short: 300.00 read as 30
            raise InvalidFile("the file ends in the middle of a row", len(self.rows) + 1)

    def _end_cell(self) -> None:
        if self._row is None or self._lines is None:
            return
        if len(self._row) + self._span > MAX_COLUMNS:
            raise self._too_wide()
        lines = [" ".join(line.split()) for line in self._lines]
        if len(lines) == self._span:  # a header spanning n columns, one line each
            self._row.extend(lines)
        else:
            self._row.extend([" ".join(line for line in lines if line)] + [""] * (self._span - 1))
        self._lines = None

    def _end_row(self) -> None:
        self._end_cell()
        if self._row is not None:
            self.rows.append(self._row)
            self._row = None

    def _too_wide(self) -> InvalidFile:
        return InvalidFile(f"expected 1 to {MAX_COLUMNS} columns", len(self.rows) + 1)


def html_table(data: bytes) -> list[list[str]]:
    """Every <tr> of an HTML page saved as .xls (ISO-8859-1), one cell per column.

    A cell spanning n columns fills the first and leaves the rest empty, unless its text has
    exactly n lines (split at <br>): then each line names one column.
    """
    table = _Table()
    table.feed(data.decode("iso-8859-1"))
    table.close()
    return table.rows


def csv_rows(data: bytes) -> Rows:
    """A comma-separated UTF-8 file, with or without a byte order mark."""
    try:
        return list(csv.reader(StringIO(data.decode("utf-8-sig"), newline="")))
    except UnicodeDecodeError, csv.Error:
        raise InvalidFile("Not a CSV file this reader understands.") from None
