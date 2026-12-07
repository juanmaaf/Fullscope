"""Read a bank file with its profile: a pure core, no database (ADR-0019)."""

from fullscope.imports.profile import Cells, InvalidFile, Profile, Row, Statement


def read(data: bytes, profile: Profile) -> Statement:
    sheet = profile.load(data)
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
        cells = Cells(
            number,
            {
                name: values[position[name]] if position[name] < len(values) else ""
                for name in profile.columns
            },
        )
        if profile.currency_column is not None:
            row_currency = cells.text(profile.currency_column)
            if not row_currency or currency not in ("", row_currency):
                raise cells.error(profile.currency_column, "every row needs the same currency")
            currency = row_currency
        row = profile.row(cells)
        if row is None:
            continue
        if rows:
            older, newer = (row, rows[-1]) if profile.newest_first else (rows[-1], row)
            if older.date > newer.date:
                raise InvalidFile("rows are not in date order", number)
        rows.append(row)

    if not rows:
        raise InvalidFile("The file has no movements.")
    return Statement(currency, rows[::-1] if profile.newest_first else rows)
