"""Fake inversis.com cash account exports for tests (#178). Generated data only, never real.

The real export is an HTML page saved as .xls in ISO-8859-1, with a loading spinner before
the table; the table has an opening and a closing balance line around the movements.
"""


def movement(
    day: str = "02/03/2026",
    *,
    value_day: str | None = None,
    kind: str = "TRANSFERENCIA FALSA",
    concept: str = "CONCEPTO FALSO",
    amount: str = "+10,00",
    balance: str = "110,00",
) -> str:
    flag = "C" if amount.startswith("-") else "A"
    return f"""
   <tr>
    <td align="center">{day}&nbsp;</td>
    <td align="center">{value_day or day}&nbsp;</td>
    <td>{kind}</td>
    <td>{concept}</td>
    <td align="center">{flag}</td>
    <td align="right">{amount}</td>
    <td align="right">{balance}</td>
   </tr>"""


def _balance_line(day: str, label: str, balance: str) -> str:
    return f"""
   <tr>
    <td align="center">{day}</td>
    <td colspan="5">{label}</td>
    <td>{balance}</td>
   </tr>"""


def html(
    movements: list[str],
    *,
    opening: tuple[str, str] = ("01/03/2026", "100,00"),
    closing: tuple[str, str] = ("31/03/2026", "110,00"),
) -> bytes:
    page = f"""
<html>
<div class="capaBlock" style="visibility:hidden"><div class="sk-circle1 sk-circle"></div></div>
<table border="1">
  <tr>
   <th>Fecha operación</th>
   <th>FECHA VALOR</th>
   <th>Tipo de operación</th>
   <th>Concepto</th>
   <th colspan="2">Cargo/Abono<br>Importe</th>
   <th>Saldo</th>
  </tr>
  {_balance_line(opening[0], "Saldo Inicio", opening[1])}
  {"".join(movements)}
  {_balance_line(closing[0], "Saldo Final", closing[1])}
</table>
</html>"""
    return page.encode("iso-8859-1")
