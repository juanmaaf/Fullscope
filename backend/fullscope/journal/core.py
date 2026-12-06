"""Checks an entry before it's stored (ADR-0015)."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from fullscope.balances.core import MAX_MINOR, format_amount
from fullscope.journal.chart import EXCHANGE_PREFIX, system_account
from fullscope.money.currencies import MINOR_UNITS


class InvalidEntry(ValueError):
    pass


@dataclass(frozen=True)
class NewPosting:
    """Posts to a user's account (give its currency) or to a system account (give its code)."""

    currency: str
    amount_minor: int  # positive = debit, negative = credit
    account_currency: str | None = None
    system_code: str | None = None


def check_entry(postings: Sequence[NewPosting]) -> None:
    """Raise InvalidEntry unless the entry can be stored."""
    if len(postings) < 2:
        raise InvalidEntry("An entry needs at least two postings.")
    totals: defaultdict[str, int] = defaultdict(int)
    for posting in postings:
        _check_posting(posting)
        totals[posting.currency] += posting.amount_minor
    for currency, total in sorted(totals.items()):
        if total:
            difference = format_amount(abs(total), MINOR_UNITS[currency])
            raise InvalidEntry(
                f"Postings in {currency} don't balance: they differ by {difference}."
            )


def _check_posting(posting: NewPosting) -> None:
    if posting.currency not in MINOR_UNITS:
        raise InvalidEntry(f"Unknown currency: {posting.currency}.")
    if posting.amount_minor == 0:
        raise InvalidEntry("A posting can't be zero.")
    if abs(posting.amount_minor) > MAX_MINOR:
        raise InvalidEntry("Amount too large.")
    if (posting.account_currency is None) == (posting.system_code is None):
        raise InvalidEntry("A posting goes to exactly one account.")
    if posting.account_currency is not None and posting.account_currency != posting.currency:
        raise InvalidEntry(f"This account is in {posting.account_currency}.")
    if posting.system_code is not None:
        if system_account(posting.system_code) is None:
            raise InvalidEntry(f"Unknown system account: {posting.system_code}.")
        exchange_currency = posting.system_code.removeprefix(EXCHANGE_PREFIX)
        if (
            posting.system_code.startswith(EXCHANGE_PREFIX)
            and exchange_currency != posting.currency
        ):
            raise InvalidEntry(f"This exchange account is in {exchange_currency}.")
