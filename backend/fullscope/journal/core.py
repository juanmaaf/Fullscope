"""Checks an entry before it's stored (ADR-0015)."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from fullscope.balances.core import MAX_MINOR, format_amount
from fullscope.journal.chart import EXCHANGE_PREFIX, UNREALISED, system_account
from fullscope.money.currencies import MINOR_UNITS


class InvalidEntry(ValueError):
    pass


@dataclass(frozen=True)
class NewPosting:
    """Posts to exactly one of: a user's account (its currency, and its id when stored),
    a system account (its code) or a category (its id; any currency, ADR-0021). A 133 posting
    also names its fund (ADR-0018)."""

    currency: str
    amount_minor: int  # positive = debit, negative = credit
    account_currency: str | None = None
    system_code: str | None = None
    category_id: int | None = None
    account_id: int | None = None
    fund_account_id: int | None = None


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
    targets = (posting.account_currency, posting.system_code, posting.category_id)
    if sum(target is not None for target in targets) != 1:
        raise InvalidEntry("A posting goes to exactly one account.")
    if posting.account_currency is not None and posting.account_currency != posting.currency:
        raise InvalidEntry(f"This account is in {posting.account_currency}.")
    if (posting.fund_account_id is not None) != (posting.system_code == UNREALISED):
        raise InvalidEntry("A 133 posting names its fund; no other posting does.")
    if posting.system_code is not None:
        if system_account(posting.system_code) is None:
            raise InvalidEntry(f"Unknown system account: {posting.system_code}.")
        exchange_currency = posting.system_code.removeprefix(EXCHANGE_PREFIX)
        if (
            posting.system_code.startswith(EXCHANGE_PREFIX)
            and exchange_currency != posting.currency
        ):
            raise InvalidEntry(f"This exchange account is in {exchange_currency}.")
