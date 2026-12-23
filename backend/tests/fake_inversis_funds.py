"""Fake Inversis funds operations exports for tests (#204). Generated data only, never real.

The real export is an HTML page saved as .xls in ISO-8859-1, with a two-row header: "Fechas"
spans the operation and settlement dates, which the second row names.
"""

HEADER = """
  <tr>
   <th colspan="2">Fechas</th>
   <th rowspan="2">Operación</th>
   <th rowspan="2">Mercado</th>
   <th rowspan="2">Operación</th>
   <th rowspan="2">ISIN</th>
   <th rowspan="2">Valor</th>
   <th rowspan="2">Títulos/NOMINAL</th>
   <th rowspan="2">Divisa</th>
   <th rowspan="2">Precio Neto</th>
   <th rowspan="2">Importe neto</th>
  </tr>"""
SUBHEADER = """
  <tr>
   <th>Operación</th>
   <th>Liquidación</th>
  </tr>"""


def operation(
    day: str = "2026-03-02",
    *,
    settled: str = "2026-03-04",
    order: str = "123456789",
    market: str = "FONDOS EXTRANJEROS",
    kind: str = "SUSCRIPCION",
    isin: str = "IE0000000001",
    fund: str = "EXAMPLE GLOBAL INDEX FUND EUR ACC",
    units: str = "12.3456789",
    currency: str = "EUR",
    price: str = "24.30000000",
    amount: str = "300.00",
) -> str:
    values = [day, settled, order, market, kind, isin, fund, units, currency, price, amount]
    return "\n  <tr>" + "".join(f"<td>{value}</td>" for value in values) + "</tr>"


def html(operations: list[str], *, header: str = HEADER + SUBHEADER) -> bytes:
    page = f"""
<html>
<table border="1">{header}{"".join(operations)}
</table>
</html>"""
    return page.encode("iso-8859-1")
