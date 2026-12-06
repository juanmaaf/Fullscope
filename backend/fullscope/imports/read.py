"""Read a bank file with its profile: a pure core, no database (ADR-0019)."""

from collections.abc import Sequence
from io import BytesIO

from python_calamine import CalamineError, CalamineWorkbook

from fullscope.imports.profile import Cells, InvalidFile, Profile, Row, Statement


def _sheet(data: bytes) -> Sequence[Sequence[object]]:
    """The first sheet's cells; empty cells are ""."""
    try:
        workbook = CalamineWorkbook.from_filelike(BytesIO(data))
        # Keep leading empty rows so row numbers match the spreadsheet's.
        return list(workbook.get_sheet_by_index(0).to_python(skip_empty_area=False))
    except CalamineError:
        raise InvalidFile("Not a spreadsheet this reader understands.") from None


def read(data: bytes, profile: Profile) -> Statement:
    sheet = _sheet(data)
    header = next(
        (i for i, cells in enumerate(sheet) if profile.columns <= {str(c).strip() for c in cells}),
        None,
    )
    if header is None:
        raise InvalidFile("No row has the expected column names.")
    position: dict[str, int] = {}
    for i, name in enumerate(sheet[header]):
        position.setdefault(str(name).strip(), i)

    rows: list[Row] = []
    currency = ""
    for number, values in enumerate(sheet[header + 1 :], start=header + 2):
        if all(value == "" for value in values):
            continue
        cells = Cells(number, {name: values[position[name]] for name in profile.columns})
        row_currency = cells.text(profile.currency_column)
        if not row_currency or currency not in ("", row_currency):
            raise cells.error(profile.currency_column, "every row needs the same currency")
        currency = row_currency
        row = profile.row(cells)
        if rows:
            older, newer = (row, rows[-1]) if profile.newest_first else (rows[-1], row)
            if older.date > newer.date:
                raise InvalidFile("rows are not in date order", number)
        rows.append(row)

    if not rows:
        raise InvalidFile("The file has no movements.")
    return Statement(currency, rows[::-1] if profile.newest_first else rows)
