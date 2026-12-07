"""Templates: a simple form in, a balanced entry out, and back again (#119, ADR-0015).

Positive = debit. Each template has a fixed shape, so the form can be rebuilt from the
postings for editing, and nothing besides the postings is stored.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from fullscope.journal.chart import EXCHANGE_PREFIX, TRANSIT, UNEXPLAINED
from fullscope.journal.core import InvalidEntry, NewPosting


class Template(StrEnum):
    EXPENSE = "expense"  # category +A, account -A
    INCOME = "income"  # account +A, category -A
    REFUND = "refund"  # account +A, expense category -A (ADR-0016)
    TRANSFER = "transfer"  # from -A, to +A; across currencies through 135.<currency> (ADR-0021)
    # The halves of an own transfer whose two dates differ (#138); only imports make them.
    TRANSIT_OUT = "transit_out"  # account -A, 572.TR +A
    TRANSIT_IN = "transit_in"  # 572.TR -A, account +A
    # Settles a flag (ADR-0017): account +A, category or 117 -A; A is signed (#138).
    ADJUSTMENT = "adjustment"


TRANSIT_TEMPLATES = (Template.TRANSIT_OUT, Template.TRANSIT_IN)


@dataclass(frozen=True)
class AccountRef:
    id: int
    currency: str


@dataclass(frozen=True)
class Form:
    template: Template
    account: AccountRef  # a transfer's "from"
    # In the account's currency, above 0; an adjustment's is the signed posting to the account.
    amount_minor: int
    category_id: int | None = None  # expense, income, refund
    to_account: AccountRef | None = None  # transfer
    to_amount_minor: int | None = None  # transfer across currencies, in the "to" currency


def _account(ref: AccountRef, minor: int) -> NewPosting:
    return NewPosting(ref.currency, minor, account_currency=ref.currency, account_id=ref.id)


def _exchange(currency: str, minor: int) -> NewPosting:
    return NewPosting(currency, minor, system_code=EXCHANGE_PREFIX + currency)


def check_form(form: Form) -> None:
    """Raise InvalidEntry when the form doesn't fit its template."""
    if form.template == Template.ADJUSTMENT:
        if form.amount_minor == 0:
            raise InvalidEntry("An adjustment can't be 0.")
    elif form.amount_minor <= 0:
        raise InvalidEntry("Enter an amount above 0.")
    if form.template == Template.TRANSFER:
        to = form.to_account
        if to is None:
            raise InvalidEntry("Choose the account the money goes to.")
        if to.id == form.account.id:
            raise InvalidEntry("Choose two different accounts.")
        if form.category_id is not None:
            raise InvalidEntry("A transfer has no category.")
        if to.currency == form.account.currency and form.to_amount_minor is not None:
            raise InvalidEntry("Both accounts are in the same currency: enter one amount.")
        if to.currency != form.account.currency and (form.to_amount_minor or 0) <= 0:
            raise InvalidEntry(f"Enter the amount received in {to.currency}.")
    else:
        if form.to_account is not None or form.to_amount_minor is not None:
            raise InvalidEntry("Only a transfer goes to a second account.")
        if form.template in TRANSIT_TEMPLATES:
            if form.category_id is not None:
                raise InvalidEntry("Money in transit has no category.")
        elif form.category_id is None and form.template != Template.ADJUSTMENT:
            raise InvalidEntry("Choose a category.")


def postings_for(form: Form) -> list[NewPosting]:
    """The entry's postings; call check_form first."""
    a, account, to = form.amount_minor, form.account, form.to_account
    match form.template:
        case Template.EXPENSE:
            return [
                NewPosting(account.currency, a, category_id=form.category_id),
                _account(account, -a),
            ]
        case Template.INCOME | Template.REFUND:
            return [
                _account(account, a),
                NewPosting(account.currency, -a, category_id=form.category_id),
            ]
        case Template.ADJUSTMENT:
            counter = (
                NewPosting(account.currency, -a, system_code=UNEXPLAINED)
                if form.category_id is None
                else NewPosting(account.currency, -a, category_id=form.category_id)
            )
            return [_account(account, a), counter]
        case Template.TRANSIT_OUT:
            return [_account(account, -a), NewPosting(account.currency, a, system_code=TRANSIT)]
        case Template.TRANSIT_IN:
            return [NewPosting(account.currency, -a, system_code=TRANSIT), _account(account, a)]
        case Template.TRANSFER:
            if to is None:
                raise InvalidEntry("Choose the account the money goes to.")
            if to.currency == account.currency:
                return [_account(account, -a), _account(to, a)]
            b = form.to_amount_minor or 0
            return [
                _account(account, -a),
                _exchange(account.currency, a),
                _account(to, b),
                _exchange(to.currency, -b),
            ]


def form_of(template: Template, postings: Sequence[NewPosting]) -> Form:
    """The form that produced these postings (the reverse of postings_for)."""
    # (account, amount) of each posting to a user's account
    accounts = [
        (AccountRef(p.account_id, p.currency), p.amount_minor)
        for p in postings
        if p.account_id is not None
    ]
    category_id = next((p.category_id for p in postings if p.category_id is not None), None)
    if template == Template.TRANSFER:
        source, sent = next(item for item in accounts if item[1] < 0)
        target, received = next(item for item in accounts if item[1] > 0)
        to_amount = received if target.currency != source.currency else None
        return Form(template, source, -sent, None, target, to_amount)
    [(account, amount)] = accounts
    if template == Template.ADJUSTMENT:
        return Form(template, account, amount, category_id)
    return Form(template, account, abs(amount), category_id)
