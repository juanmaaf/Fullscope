"""Fake Revolut account statements (English CSV) for tests (#179). Generated data only, never real.

The real export is UTF-8, comma-separated, oldest first by Completed Date; reverted rows have
no Completed Date and no Balance.
"""

HEADER = "Type,Product,Started Date,Completed Date,Description,Amount,Fee,Currency,State,Balance"


def movement(
    completed: str = "2026-03-02 9:05:00",
    *,
    started: str | None = None,
    kind: str = "CARD_PAYMENT",
    product: str = "Current",
    description: str = "Fake Shop",
    amount: str = "-4.50",
    fee: str = "0.00",
    currency: str = "EUR",
    state: str = "COMPLETED",
    balance: str = "95.50",
) -> str:
    return ",".join(
        [kind, product, started or completed, completed, description]
        + [amount, fee, currency, state, balance]
    )


def reverted(started: str = "2026-03-02 10:00:00", amount: str = "-7.00") -> str:
    return f"CARD_PAYMENT,Current,{started},,Fake Refused Shop,{amount},0.00,EUR,REVERTED,"


def csv(lines: list[str], header: str = HEADER) -> bytes:
    return "\n".join([header, *lines, ""]).encode()
