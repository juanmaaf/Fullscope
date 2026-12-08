"""Templates: a simple form in, a balanced entry out, and back again (#119, ADR-0015).

Positive = debit. Each template has a fixed shape, so the form can be rebuilt from the
postings for editing, and nothing besides the postings is stored.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

from fullscope.journal.chart import EXCHANGE_PREFIX, TRANSIT, UNEXPLAINED
from fullscope.journal.core import InvalidEntry, NewPosting


class Template(StrEnum):
    EXPENSE = "expense"  # category +A, account -A
    INCOME = "income"  # account +A, category -A
    REFUND = "refund"  # account +A, expense category -A (ADR-0016)
    TRANSFER = "transfer"  # from -A, to +A; across currencies through 135.<currency> (ADR-0021)
    # account -A, my category +mine (left out when 0), each person +theirs (ADR-0024)
    SPLIT = "split"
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
class Share:
    """A person's share of a split."""

    account: AccountRef
    amount_minor: int


@dataclass(frozen=True)
class Form:
    template: Template
    account: AccountRef  # a transfer's "from"
    # In the account's currency, above 0; an adjustment's is the signed posting to the account.
    amount_minor: int
    category_id: int | None = None  # expense, income, refund
    to_account: AccountRef | None = None  # transfer
    to_amount_minor: int | None = None  # transfer across currencies, in the "to" currency
    # split: my share (0 or above; the category's) and the people's, in the account's currency
    my_share_minor: int = 0
    shares: tuple[Share, ...] = ()


def even_split(total_minor: int, people: int, with_me: bool) -> tuple[int, list[int]]:
    """(my share, the people's) of an even split (ADR-0024, ADR-0020).

    Each share is rounded once, half away from zero; the rest goes to me, or to the last
    person when I'm not in it, so the shares always add up to the total.
    """
    if people < 1:
        raise InvalidEntry("Add at least one person to the split.")
    parties = people + with_me
    each = int((Decimal(total_minor) / parties).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    rest = total_minor - each * (parties - 1)
    if with_me:
        return rest, [each] * people
    return 0, [each] * (people - 1) + [rest]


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
    if form.template != Template.SPLIT and (form.shares or form.my_share_minor):
        raise InvalidEntry("Only a split has shares.")
    if form.template == Template.SPLIT:
        _check_split(form)
    elif form.template == Template.TRANSFER:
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


def _check_split(form: Form) -> None:
    if form.to_account is not None or form.to_amount_minor is not None:
        raise InvalidEntry("Only a transfer goes to a second account.")
    if not form.shares:
        raise InvalidEntry("Add at least one person to the split.")
    if form.my_share_minor < 0:
        raise InvalidEntry("Your share must be 0 or above.")
    if form.my_share_minor > 0 and form.category_id is None:
        raise InvalidEntry("Choose a category for your share.")
    if form.my_share_minor == 0 and form.category_id is not None:
        raise InvalidEntry("Your share is 0: leave the category out.")
    ids = [share.account.id for share in form.shares]
    if len(set(ids)) != len(ids):
        raise InvalidEntry("A person is in the split twice.")
    if form.account.id in ids:
        raise InvalidEntry("The account that pays can't also be a person in the split.")
    for share in form.shares:
        if share.amount_minor <= 0:
            raise InvalidEntry("Each person's share must be above 0.")
        if share.account.currency != form.account.currency:
            currency = form.account.currency
            raise InvalidEntry(
                f"Everyone in a split shares the paying account's currency, {currency}."
            )
    if form.my_share_minor + sum(share.amount_minor for share in form.shares) != form.amount_minor:
        raise InvalidEntry("The shares don't add up to the total.")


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
        case Template.SPLIT:
            mine = form.my_share_minor
            return [
                _account(account, -a),
                *(
                    [NewPosting(account.currency, mine, category_id=form.category_id)]
                    if mine
                    else []
                ),
                *(_account(share.account, share.amount_minor) for share in form.shares),
            ]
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
    if template == Template.SPLIT:
        [(payer, paid)] = [item for item in accounts if item[1] < 0]
        mine = next((p.amount_minor for p in postings if p.category_id is not None), 0)
        shares = tuple(Share(ref, minor) for ref, minor in accounts if minor > 0)
        return Form(template, payer, -paid, category_id, my_share_minor=mine, shares=shares)
    [(account, amount)] = accounts
    if template == Template.ADJUSTMENT:
        return Form(template, account, amount, category_id)
    return Form(template, account, abs(amount), category_id)
