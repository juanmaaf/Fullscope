"""Export everything to the documented format (docs/using/export-format.md).

Import loads it into an empty install with the same rules as the API, in one transaction:
any error writes nothing.
No account credentials or sessions are exported.
"""

import json
from collections import Counter
from datetime import UTC, date, datetime
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from fullscope.accounts import service as accounts_service
from fullscope.accounts.core import AccountType
from fullscope.accounts.models import Account
from fullscope.balances.core import InvalidAmount, format_amount, parse_amount
from fullscope.balances.models import Balance
from fullscope.categories import service as categories_service
from fullscope.categories.models import Category
from fullscope.entries import service as entries_service
from fullscope.entries.core import (
    TRANSIT_TEMPLATES,
    Template,
    check_form,
    form_of,
    postings_for,
)
from fullscope.journal.core import InvalidEntry, NewPosting, check_entry
from fullscope.journal.models import Entry, Posting
from fullscope.money.currencies import MINOR_UNITS
from fullscope.rates.core import InvalidRate, check_rate
from fullscope.rates.models import BaseCurrency, ExchangeRate

FORMAT = "fullscope"
VERSION = 2  # 2 adds categories and entries (#121); 1 still imports


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BalanceItem(_Strict):
    date: date
    amount: str


class AccountItem(_Strict):
    name: str
    type: AccountType
    currency: str
    balances: list[BalanceItem]


class RateItem(_Strict):
    currency: str
    date: date
    rate: str


class CategoryItem(_Strict):
    default_key: str | None  # a default's key; None for the user's own
    name: str | None  # None: a default keeps its translated name
    parent_code: str
    hidden: bool


class CategoryRef(_Strict):
    """A posting's category: a default by its key, the user's own by name. Exactly one."""

    default_key: str | None = None
    name: str | None = None


class PostingItem(_Strict):
    """Exactly one target: an account by name, a system account by code, or a category."""

    account: str | None = None
    system_code: str | None = None
    category: CategoryRef | None = None
    currency: str
    amount: str  # positive = debit


class EntryItem(_Strict):
    date: date
    template: Template
    note: str | None
    postings: list[PostingItem]
    # The later half of money in transit: the index of its earlier half in `entries` (#138).
    transit_of: int | None = None


class ExportFile(_Strict):
    format: Literal["fullscope"]
    version: Literal[1, 2]
    exported_at: datetime
    base_currency: str | None
    accounts: list[AccountItem]
    rates: list[RateItem]
    categories: list[CategoryItem] | None = None  # version 2 only
    entries: list[EntryItem] | None = None  # version 2 only, by date then the order added


class InvalidImport(ValueError):
    pass


class NotEmpty(Exception):
    pass


def export(db: Session) -> ExportFile:
    balances: dict[int, list[BalanceItem]] = {}
    for b in db.scalars(select(Balance).order_by(Balance.date)):
        account = db.get_one(Account, b.account_id)
        amount = format_amount(b.amount_minor, MINOR_UNITS[account.currency])
        balances.setdefault(b.account_id, []).append(BalanceItem(date=b.date, amount=amount))
    return ExportFile(
        format=FORMAT,
        version=VERSION,
        exported_at=datetime.now(UTC),
        base_currency=db.scalar(select(BaseCurrency.code)),
        accounts=[
            AccountItem(
                name=a.name,
                type=AccountType(a.type),
                currency=a.currency,
                balances=balances.get(a.id, []),
            )
            for a in db.scalars(select(Account).order_by(Account.name_key))
        ],
        rates=[
            RateItem(currency=r.currency, date=r.date, rate=r.rate)
            for r in db.scalars(
                select(ExchangeRate).order_by(ExchangeRate.currency, ExchangeRate.date)
            )
        ],
        categories=[
            CategoryItem(
                default_key=c.default_key, name=c.name, parent_code=c.parent_code, hidden=c.hidden
            )
            for c in db.scalars(select(Category).order_by(Category.id))
        ],
        entries=_entry_items(db),
    )


def _entry_items(db: Session) -> list[EntryItem]:
    entries = list(
        db.scalars(
            select(Entry).options(selectinload(Entry.postings)).order_by(Entry.date, Entry.id)
        )
    )
    # The earlier half of money in transit comes first: its date is earlier.
    index = {e.id: i for i, e in enumerate(entries)}
    return [
        EntryItem(
            date=e.date,
            template=Template(e.template),
            note=e.note,
            postings=[_posting_item(db, p) for p in sorted(e.postings, key=lambda p: p.id)],
            transit_of=None if e.transit_of_id is None else index[e.transit_of_id],
        )
        for e in entries
    ]


def _posting_item(db: Session, p: Posting) -> PostingItem:
    item = PostingItem(
        system_code=p.system_code,
        currency=p.currency,
        amount=format_amount(p.amount_minor, MINOR_UNITS[p.currency]),
    )
    if p.account_id is not None:
        item.account = db.get_one(Account, p.account_id).name
    if p.category_id is not None:
        c = db.get_one(Category, p.category_id)
        item.category = (
            CategoryRef(default_key=c.default_key) if c.default_key else CategoryRef(name=c.name)
        )
    return item


def parse(data: Any) -> ExportFile:
    """Check the format and version first, for a clear message, then the whole file."""
    fields = cast(dict[str, Any], data) if isinstance(data, dict) else {}
    if fields.get("format") != FORMAT:
        raise InvalidImport("Not a Fullscope export file.")
    version = fields.get("version")
    # type() and not isinstance(): true is an int in Python, and Pydantic takes true or 1.0 as 1.
    if type(version) is not int:
        raise InvalidImport("version: Input should be 1 or 2")
    if version > VERSION:
        raise InvalidImport("This file was made by a newer Fullscope. Upgrade first.")
    try:
        # Strict JSON mode: dates must be "YYYY-MM-DD" strings (lax mode would turn a
        # number into a date).
        file = ExportFile.model_validate_json(json.dumps(data), strict=True)
    except ValidationError as e:
        first = e.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        raise InvalidImport(f"{where}: {first['msg']}") from e
    has_journal = (file.categories is not None, file.entries is not None)
    if file.version == 1 and any(has_journal):
        raise InvalidImport("version: a version 1 file has no categories or entries.")
    if file.version == 2 and not all(has_journal):
        raise InvalidImport("version: a version 2 file needs categories and entries.")
    return file


def _is_empty(db: Session) -> bool:
    return all(
        db.scalar(select(model).limit(1)) is None for model in (Account, ExchangeRate, BaseCurrency)
    )


def _currency(code: str, where: str) -> str:
    if code not in MINOR_UNITS:
        raise InvalidImport(f"{where}: {code!r} is not an ISO 4217 currency code.")
    return code


def import_file(db: Session, data: ExportFile) -> None:
    if not _is_empty(db):
        raise NotEmpty(
            "Import only works on an empty Fullscope: no accounts, rates or base currency."
        )
    try:
        _write(db, data)
    except Exception:
        db.rollback()
        raise
    db.commit()


def _write(db: Session, data: ExportFile) -> None:
    now = datetime.now(UTC)
    base = data.base_currency
    if base is not None:
        db.add(BaseCurrency(id=1, code=_currency(base, "base_currency"), set_at=now))

    for i, item in enumerate(data.accounts):
        where = f"accounts.{i} ({item.name})"
        account = Account(type=item.type, currency=_currency(item.currency, where), created_at=now)
        try:
            accounts_service.set_name(db, account, item.name)
        except (accounts_service.InvalidAccount, accounts_service.DuplicateName) as e:
            raise InvalidImport(f"{where}: {e}") from e
        db.add(account)
        db.flush()  # gives the account its id, and makes its name count for duplicates
        seen: set[date] = set()
        for j, b in enumerate(item.balances):
            if b.date in seen:
                raise InvalidImport(f"{where}.balances.{j}: a second balance on {b.date}.")
            seen.add(b.date)
            try:
                minor = parse_amount(b.amount, MINOR_UNITS[account.currency])
            except InvalidAmount as e:
                raise InvalidImport(f"{where}.balances.{j}: {e}") from e
            db.add(Balance(account_id=account.id, date=b.date, amount_minor=minor, created_at=now))

    seen_rates: set[tuple[str, date]] = set()
    for i, r in enumerate(data.rates):
        where = f"rates.{i}"
        currency = _currency(r.currency, where)
        if base is None or currency == base:
            raise InvalidImport(f"{where}: a rate needs a base currency other than {currency}.")
        if (currency, r.date) in seen_rates:
            raise InvalidImport(f"{where}: a second {currency} rate on {r.date}.")
        seen_rates.add((currency, r.date))
        try:
            rate = check_rate(r.rate)
        except InvalidRate as e:
            raise InvalidImport(f"{where}: {e}") from e
        db.add(ExchangeRate(currency=currency, date=r.date, rate=rate, created_at=now))

    if data.categories is not None:
        _write_categories(db, data.categories, now)
    written: list[Entry] = []
    for i, item in enumerate(data.entries or []):
        where = f"entries.{i}"
        entry = _write_entry(db, item, where, now)
        if item.transit_of is not None:
            entry.transit_of_id = _earlier_half(entry, item.transit_of, written, where).id
        written.append(entry)
    linked = {e.transit_of_id for e in written}
    for i, entry in enumerate(written):
        if entry.template in TRANSIT_TEMPLATES and entry.transit_of_id is None:
            if entry.id not in linked:
                raise InvalidImport(f"entries.{i}: half of money in transit without the other.")


def _earlier_half(entry: Entry, index: int, written: list[Entry], where: str) -> Entry:
    """The entry `transit_of` points to, checked: the other half of the same move (#138)."""
    other = {Template.TRANSIT_OUT: Template.TRANSIT_IN, Template.TRANSIT_IN: Template.TRANSIT_OUT}
    earlier = written[index] if 0 <= index < len(written) else None
    move = {(p.currency, abs(p.amount_minor)) for p in entry.postings}
    if (
        earlier is None
        or other.get(Template(entry.template)) != earlier.template
        or {(p.currency, abs(p.amount_minor)) for p in earlier.postings} != move
        or any(e.transit_of_id == earlier.id for e in written)
    ):
        raise InvalidImport(f"{where}: transit_of must point to an earlier entry, its other half.")
    return earlier


def _write_categories(db: Session, items: list[CategoryItem], now: datetime) -> None:
    """The file's categories replace the install's: no posting can use one yet (import needs no
    accounts). Defaults are matched by key, so they keep their translated name; those missing
    from the file were deleted or merged, and those missing from the install come back."""
    kept = {item.default_key for item in items if item.default_key is not None}
    defaults: dict[str, Category] = {}
    for category in db.scalars(select(Category)):
        if category.default_key in kept:
            # Only the file's names count: one renamed here mustn't block one the file sets.
            category.name = category.name_key = None
            defaults[category.default_key] = category
        else:
            db.delete(category)
    db.flush()
    seen: set[str] = set()
    for i, item in enumerate(items):
        where = f"categories.{i}"
        try:
            categories_service.check_parent(item.parent_code)
            key = item.default_key
            if key is None:
                if item.name is None:
                    raise InvalidImport(f"{where}: a category of your own needs a name.")
                category = Category(created_at=now)
            else:
                if key in seen:
                    raise InvalidImport(f"{where}: a second default category {key!r}.")
                seen.add(key)
                category = defaults.get(key) or Category(default_key=key, created_at=now)
            category.parent_code, category.hidden = item.parent_code, item.hidden
            if item.name is None:
                category.name = category.name_key = None
            else:
                categories_service.set_name(db, category, item.name)
            db.add(category)
            db.flush()  # makes its name count for duplicates
        except (categories_service.InvalidCategory, categories_service.DuplicateName) as e:
            raise InvalidImport(f"{where}: {e}") from e


def _category_id(db: Session, ref: CategoryRef, where: str) -> int:
    if (ref.default_key is None) == (ref.name is None):
        raise InvalidImport(f"{where}: name a category by default_key or by name, not both.")
    if ref.default_key is not None:
        found = select(Category.id).where(Category.default_key == ref.default_key)
    else:
        found = select(Category.id).where(Category.name_key == (ref.name or "").casefold())
    category_id = db.scalar(found)
    if category_id is None:
        raise InvalidImport(f"{where}: no such category.")
    return category_id


def _new_posting(db: Session, p: PostingItem, where: str) -> NewPosting:
    currency = _currency(p.currency, where)
    try:
        minor = parse_amount(p.amount, MINOR_UNITS[currency])
    except InvalidAmount as e:
        raise InvalidImport(f"{where}: {e}") from e
    account = None
    if p.account is not None:
        account = db.scalar(select(Account).where(Account.name == p.account))
        if account is None:
            raise InvalidImport(f"{where}: no account named {p.account!r}.")
    return NewPosting(
        currency,
        minor,
        account_currency=None if account is None else account.currency,
        system_code=p.system_code,
        category_id=None if p.category is None else _category_id(db, p.category, where),
        account_id=None if account is None else account.id,
    )


def _write_entry(db: Session, item: EntryItem, where: str, now: datetime) -> Entry:
    """The same checks as the API, and the postings must be exactly what the template makes."""
    new = [_new_posting(db, p, f"{where}.postings.{j}") for j, p in enumerate(item.postings)]
    try:
        check_entry(new)
        try:
            form = form_of(item.template, new)
        except (StopIteration, ValueError) as e:
            raise InvalidEntry(f"These postings don't make a {item.template}.") from e
        check_form(form)
        # A hidden category is fine: it was chosen before it was hidden.
        entries_service.check_category(db, form, kept_category_id=form.category_id)
        if Counter(postings_for(form)) != Counter(new):
            raise InvalidEntry(f"These postings don't make a {item.template}.")
        note = entries_service.clean_note(item.note)
    except InvalidEntry as e:
        raise InvalidImport(f"{where}: {e}") from e
    entry = Entry(date=item.date, template=item.template, note=note, created_at=now)
    entry.postings.extend(
        Posting(
            account_id=p.account_id,
            system_code=p.system_code,
            category_id=p.category_id,
            currency=p.currency,
            amount_minor=p.amount_minor,
        )
        for p in new
    )
    db.add(entry)
    db.flush()  # entries on the same date keep the file's order
    return entry
