"""Create, read, replace and delete entries made from a template."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from fullscope.accounts.core import FUNDS, AccountType, kind_of
from fullscope.accounts.core import Kind as AccountKind
from fullscope.accounts.models import Account
from fullscope.balances.core import InvalidAmount, format_amount, parse_amount
from fullscope.categories.models import Category
from fullscope.closing import service as closing
from fullscope.entries.core import (
    FUND_TEMPLATES,
    GAIN_TEMPLATES,
    TRANSIT_TEMPLATES,
    AccountRef,
    Form,
    Share,
    Template,
    check_form,
    even_split,
    form_of,
    postings_for,
)
from fullscope.funds import service as funds
from fullscope.funds.core import NeedsValue, cost_removed
from fullscope.journal.chart import CATEGORY_PARENTS, Kind, system_account_of
from fullscope.journal.core import InvalidEntry, NewPosting, check_entry
from fullscope.journal.models import Entry, Posting
from fullscope.money.currencies import MINOR_UNITS

NOTE_MAX = 1000
HALF = "Half of an own transfer: delete it or undo the import."


class NotFound(Exception):
    pass


def clean_note(text: str | None) -> str | None:
    note = (text or "").strip()
    if len(note) > NOTE_MAX:
        raise InvalidEntry(f"A note has {NOTE_MAX} characters at most.")
    return note or None


@dataclass(frozen=True)
class PersonShare:
    account_id: int
    amount: str | None = None  # None in an even split


@dataclass(frozen=True)
class SplitDraft:
    """A split's shares as typed (ADR-0024). Even: computed, with me in it when the form
    has a category."""

    people: Sequence[PersonShare]
    my_share: str | None = None  # None in an even split
    even: bool = False


@dataclass(frozen=True)
class Draft:
    """The form as typed: amounts as decimal text in the accounts' currencies."""

    template: Template
    date: date
    note: str | None
    account_id: int
    amount: str
    category_id: int | None = None
    to_account_id: int | None = None
    to_amount: str | None = None
    split: SplitDraft | None = None
    whole: bool = False  # a redemption or switch of the whole holding removes all the cost


_CATEGORY_KIND = {
    Template.EXPENSE: Kind.EXPENSE,
    Template.SPLIT: Kind.EXPENSE,
    Template.REFUND: Kind.EXPENSE,
    Template.REDEMPTION: Kind.EXPENSE,  # a fee taken by redeeming units (ADR-0018)
    Template.INCOME: Kind.INCOME,
}


def _ref(db: Session, account_id: int) -> AccountRef:
    account = db.get(Account, account_id)
    if account is None:
        raise InvalidEntry("No such account.")
    return AccountRef(account.id, account.currency)


def _minor(text: str, currency: str) -> int:
    try:
        return parse_amount(text, MINOR_UNITS[currency])
    except InvalidAmount as e:
        raise InvalidEntry(str(e)) from e


def _form(
    db: Session, draft: Draft, kept_category_id: int | None = None, entry_id: int | None = None
) -> Form:
    """Check the draft against the database and its template; `kept_category_id` may be hidden,
    `entry_id` is the entry being replaced."""
    if draft.template in TRANSIT_TEMPLATES:
        raise InvalidEntry("Money in transit comes from confirming an import.")
    account = _ref(db, draft.account_id)
    to = None if draft.to_account_id is None else _ref(db, draft.to_account_id)
    # Parsed whenever given, so check_form can refuse it outside a transfer.
    to_currency = (to or account).currency
    to_amount = None if draft.to_amount is None else _minor(draft.to_amount, to_currency)
    amount = _minor(draft.amount, account.currency)
    if draft.template == Template.ADJUSTMENT:
        amount = to_posting(db, account.id, amount)
    form = Form(
        draft.template,
        account,
        amount,
        draft.category_id,
        to,
        to_amount,
    )
    form = with_split(db, form, draft.split)
    form = with_fund_legs(db, form, draft.date, draft.whole, entry_id)
    check_form(form)
    check_category(db, form, kept_category_id)
    check_people(db, form)
    return form


def with_split(db: Session, form: Form, split: SplitDraft | None) -> Form:
    """The form with its split's shares, in the paying account's currency; check_form after."""
    if split is None:
        return form
    if form.template != Template.SPLIT:
        raise InvalidEntry("Only a split has shares.")
    currency = form.account.currency
    refs = [_ref(db, person.account_id) for person in split.people]
    if split.even:
        if split.my_share is not None or any(p.amount is not None for p in split.people):
            raise InvalidEntry("An even split takes no amounts.")
        with_me = form.category_id is not None
        mine, amounts = even_split(form.amount_minor, len(refs), with_me)
    else:
        if split.my_share is None or any(p.amount is None for p in split.people):
            raise InvalidEntry("Enter every share, or split it evenly.")
        mine = _minor(split.my_share, currency)
        amounts = [_minor(p.amount or "", currency) for p in split.people]
    shares = tuple(Share(ref, minor) for ref, minor in zip(refs, amounts, strict=True))
    return replace(form, my_share_minor=mine, shares=shares)


NEEDS_VALUE = "Record the fund's value first."


def with_fund_legs(
    db: Session, form: Form, on: date, whole: bool, entry_id: int | None = None
) -> Form:
    """A redemption's or switch's gain, or a set cost's change to the cost (typed: the new
    cost), from the fund without `entry_id` (ADR-0018). A redemption or switch reads the fund
    at the end of the day before it: a value on its own date is end of day, after it."""
    if whole and form.template not in GAIN_TEMPLATES:
        raise InvalidEntry("Only a redemption or a switch takes the whole holding.")
    if form.template not in FUND_TEMPLATES:
        return form
    check_funds(db, form)
    fund = form.account
    if form.template == Template.SET_COST:
        if form.amount_minor < 0:
            raise InvalidEntry("A cost can't be below 0.")
        now = funds.position_of(db, fund.id, on, entry_id)
        if now is None:
            raise InvalidEntry(NEEDS_VALUE)
        if form.amount_minor == now.cost_minor:
            cost = format_amount(now.cost_minor, MINOR_UNITS[fund.currency])
            raise InvalidEntry(f"The fund's cost is already {cost}.")
        return replace(form, amount_minor=form.amount_minor - now.cost_minor)
    check_form(form)
    before = funds.position_of(db, fund.id, on - timedelta(days=1), entry_id)
    cost, book = (before.cost_minor, before.value_minor) if before else (0, 0)
    try:
        removed = cost_removed(cost, book, form.amount_minor, whole)
    except NeedsValue as e:
        raise InvalidEntry(NEEDS_VALUE) from e
    return replace(form, gain_minor=form.amount_minor - removed)


def check_funds(db: Session, form: Form) -> None:
    """A redemption, switch or set cost is a fund's or pension plan's; a switch goes to one of
    the same kind, a redemption out of the funds (ADR-0018)."""
    if form.template not in FUND_TEMPLATES:
        return
    fund = db.get_one(Account, form.account.id)
    if fund.type not in FUNDS:
        raise InvalidEntry("Choose a fund or a pension plan.")
    if form.account.currency != fund.currency:
        raise InvalidEntry(f"This fund is in {fund.currency}.")
    if form.to_account is None:
        return
    to = db.get_one(Account, form.to_account.id)
    if form.template == Template.SWITCH and to.type != fund.type:
        raise InvalidEntry("A switch goes to another fund of the same kind.")
    if form.template == Template.REDEMPTION and to.type in FUNDS:
        raise InvalidEntry("Between funds, use a switch.")


def check_people(db: Session, form: Form) -> None:
    """Only a person's account takes a share of a split (ADR-0024)."""
    for share in form.shares:
        if db.get_one(Account, share.account.id).type != AccountType.PERSON:
            raise InvalidEntry("Only a person's account can take a share.")


def to_posting(db: Session, account_id: int, change_minor: int) -> int:
    """An adjustment's change to the account's amount -> its posting to the account, and back.

    A liability's amount is what's owed, so a credit raises it (#138).
    """
    account = db.get_one(Account, account_id)
    owed = kind_of(AccountType(account.type)) == AccountKind.LIABILITY
    return -change_minor if owed else change_minor


def check_category(db: Session, form: Form, kept_category_id: int | None = None) -> None:
    """The form's category exists, is of its template's kind (an adjustment's can be either),
    and isn't hidden unless kept."""
    if form.category_id is None:
        return
    category = db.get(Category, form.category_id)
    if category is None:
        raise InvalidEntry("No such category.")
    kind = _CATEGORY_KIND.get(form.template)
    if kind is not None and CATEGORY_PARENTS[category.parent_code] != kind:
        raise InvalidEntry(f"Choose an {kind} category.")
    if category.hidden and category.id != kept_category_id:
        raise InvalidEntry("This category is hidden.")


def _postings(form: Form) -> list[Posting]:
    new = postings_for(form)
    check_entry(new)
    return [
        Posting(
            account_id=p.account_id,
            system_code=p.system_code,
            category_id=p.category_id,
            currency=p.currency,
            amount_minor=p.amount_minor,
            fund_account_id=p.fund_account_id,
        )
        for p in new
    ]


def _get(db: Session, entry_id: int) -> Entry:
    entry = db.get(Entry, entry_id)
    if entry is None:
        raise NotFound
    return entry


def form_of_entry(entry: Entry) -> Form:
    stored = [
        NewPosting(
            p.currency,
            p.amount_minor,
            account_currency=p.currency if p.account_id is not None else None,
            system_code=p.system_code,
            category_id=p.category_id,
            account_id=p.account_id,
            fund_account_id=p.fund_account_id,
        )
        for p in entry.postings
    ]
    return form_of(Template(entry.template), stored)


def code_and_name(db: Session, posting: Posting) -> tuple[str, str | None]:
    """The PGC code a posting shows (ADR-0016) and the user's own name for its target.

    A user's account shows its system account's code, a category its parent's. System accounts
    and default categories have no name here: the frontend translates them.
    """
    if posting.account_id is not None:
        account = db.get_one(Account, posting.account_id)
        return system_account_of(AccountType(account.type)).code, account.name
    if posting.category_id is not None:
        category = db.get_one(Category, posting.category_id)
        return category.parent_code, category.name
    return str(posting.system_code), None  # set: ck_posting_one_target


def add_entry(db: Session, form: Form, on: date, note: str | None = None) -> Entry:
    """Add the entry of a checked form to the session, without committing (imports, #135)."""
    entry = Entry(date=on, template=form.template, note=note, created_at=datetime.now(UTC))
    entry.postings.extend(_postings(form))
    db.add(entry)
    return entry


def create_entry(db: Session, draft: Draft, confirmed: bool = False) -> Entry:
    """`confirmed`: the user agreed to change a closed month (#139)."""
    form = _form(db, draft)
    closing.check_open(db, [draft.date], confirmed)
    entry = add_entry(db, form, draft.date, clean_note(draft.note))
    db.commit()
    return entry


def get_entry(db: Session, entry_id: int) -> Entry:
    return _get(db, entry_id)


PAGE = 100


def list_entries(
    db: Session,
    account_id: int | None = None,
    start: date | None = None,
    end: date | None = None,
    offset: int = 0,
    template: Template | None = None,
) -> tuple[list[Entry], bool]:
    """A page of entries, newest first, then last added first; True if older ones remain."""
    # Postings in one query, not one per entry: each row is built from them.
    query = (
        select(Entry)
        .options(selectinload(Entry.postings))
        .order_by(Entry.date.desc(), Entry.id.desc())
    )
    if account_id is not None:
        # A fund's own entries include its set costs, which post only to its 133 (ADR-0018).
        mine = or_(Posting.account_id == account_id, Posting.fund_account_id == account_id)
        query = query.where(Entry.postings.any(mine))
    if template is not None:
        query = query.where(Entry.template == template)
    if start is not None:
        query = query.where(Entry.date >= start)
    if end is not None:
        query = query.where(Entry.date <= end)
    entries = list(db.scalars(query.offset(offset).limit(PAGE + 1)))
    return entries[:PAGE], len(entries) > PAGE


def replace_entry(db: Session, entry_id: int, draft: Draft, confirmed: bool = False) -> Entry:
    """Replace the date, note and postings; the template stays (#119). Moving an entry into or
    out of a closed month changes it, so both dates are checked (#139)."""
    entry = _get(db, entry_id)
    if entry.template in TRANSIT_TEMPLATES:
        raise InvalidEntry(HALF)
    if draft.template != entry.template:
        raise InvalidEntry("An entry keeps its template: delete it and add a new one.")
    kept = form_of_entry(entry).category_id
    postings = _postings(_form(db, draft, kept_category_id=kept, entry_id=entry.id))
    closing.check_open(db, [entry.date, draft.date], confirmed)
    entry.date, entry.note = draft.date, clean_note(draft.note)
    entry.postings.clear()
    entry.postings.extend(postings)
    db.commit()
    return entry


def halves(db: Session, entry: Entry) -> list[Entry]:
    """The entry, and its other half if it's half of an own transfer in transit (#138)."""
    if entry.transit_of_id is not None:
        return [db.get_one(Entry, entry.transit_of_id), entry]
    later = db.scalar(select(Entry).where(Entry.transit_of_id == entry.id))
    return [entry] if later is None else [entry, later]


def delete_halves(db: Session, entry: Entry) -> None:
    """Delete the entry with its other half, if it has one, without committing.

    The later half goes first: deleting the earlier one first would let the database's cascade
    remove the later one behind the session's back.
    """
    for half in reversed(halves(db, entry)):
        db.delete(half)
        db.flush()


def delete_entry(db: Session, entry_id: int, confirmed: bool = False) -> None:
    """Delete the entry, with its other half: a half alone would leave money in transit."""
    entry = _get(db, entry_id)
    closing.check_open(db, [half.date for half in halves(db, entry)], confirmed)
    delete_halves(db, entry)
    db.commit()
