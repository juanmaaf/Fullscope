"""Export everything to the documented format (docs/using/export-format.md).

Import loads it into an empty install with the same rules as the API, in one transaction:
any error writes nothing.
No account credentials or sessions are exported.
"""

import json
from collections import Counter
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field, NonNegativeInt, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from fullscope.accounts import service as accounts_service
from fullscope.accounts.core import FUNDS, ISIN_PATTERN, UNITS_PATTERN, AccountType
from fullscope.accounts.models import Account
from fullscope.balances.core import InvalidAmount, format_amount, parse_amount
from fullscope.balances.models import Balance
from fullscope.budgets import core as budgets_core
from fullscope.budgets import service as budgets_service
from fullscope.budgets.models import BudgetLimit
from fullscope.categories import service as categories_service
from fullscope.categories.models import Category
from fullscope.closing import core as closing_core
from fullscope.closing import service as closing_service
from fullscope.closing.models import MonthClose
from fullscope.entries import service as entries_service
from fullscope.entries.core import (
    TRANSIT_TEMPLATES,
    Template,
    check_form,
    form_of,
    postings_for,
)
from fullscope.imports.core import StagedRow, repeat_of, row_hash
from fullscope.imports.models import FundRowEntry, ImportBatch, ImportRow, StagedFundRow
from fullscope.imports.service import FUND_SOURCE, SOURCES
from fullscope.journal.core import InvalidEntry, NewPosting, check_entry
from fullscope.journal.models import Entry, Posting
from fullscope.money.currencies import MINOR_UNITS
from fullscope.rates.core import InvalidRate, check_rate
from fullscope.rates.models import BaseCurrency, ExchangeRate
from fullscope.rules import service as rules_service
from fullscope.rules.models import CategoryRule

FORMAT = "fullscope"
# 6 adds the rows of fund operations imports (#204); 5 a fund's ISIN and units and the
# fund on 133 postings (#203); 4 budget limits (#189);
# 3 imports, rules and the closed date (#155); 2 categories and entries (#121). Earlier
# versions still import.
VERSION = 6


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
    # Version 5 on; reference data, never in a calculation (ADR-0018).
    isin: str | None = Field(default=None, pattern=ISIN_PATTERN)
    units: str | None = Field(default=None, pattern=UNITS_PATTERN)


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
    fund: str | None = None  # version 5 on: the fund (by name) of a 133 posting, only there
    currency: str
    amount: str  # positive = debit


class EntryItem(_Strict):
    date: date
    template: Template
    note: str | None
    postings: list[PostingItem]
    # The later half of money in transit: the index of its earlier half in `entries` (#138).
    transit_of: int | None = None


class LimitItem(_Strict):
    """A budget limit, or its removal, from `month` on (ADR-0023). One target only."""

    category: CategoryRef | None = None
    line: str | None = None  # a PGC 6 parent code, or 629.EF
    month: str = Field(pattern=r"^[1-9]\d{3}-(0[1-9]|1[0-2])$")  # YYYY-MM
    amount: str | None  # in the base currency; null removes the limit


class RuleItem(_Strict):
    text: str
    category: CategoryRef


class RowItem(_Strict):
    date: date
    value_date: date
    label: str  # masked at upload (#133)
    extra: str
    amount: str
    balance: str
    entry: int | None  # the index in `entries` of the entry it made or was linked to
    linked: bool
    skipped: bool
    conflict_with: tuple[int, int] | None  # [import, row] indexes of an earlier row
    # How many identical rows came before it in its file: part of its identity (#155).
    repeat: NonNegativeInt


class FundLinkItem(_Strict):
    entry: int  # the index in `entries` of an entry it made or was linked to
    linked: bool


class FundRowItem(_Strict):
    """A row of a fund operations file (ADR-0025), with the same limits as its reader."""

    operation_date: date
    settlement_date: date
    order_number: str = Field(pattern=r"^[0-9]{1,12}$")
    market: str
    kind: str = Field(min_length=1)
    isin: str = Field(pattern=ISIN_PATTERN)
    fund: str = Field(min_length=1)
    units: str = Field(pattern=r"^[0-9]{1,18}(\.[0-9]{1,7})?$")
    currency: str  # the account's
    price: str = Field(pattern=r"^-?[0-9]{1,18}(\.[0-9]{1,8})?$")
    amount: str
    skipped: bool
    entries: list[FundLinkItem]


class BalanceOfferItem(_Strict):
    date: date
    recorded: str
    file: str
    status: Literal["open", "accepted", "declined"]


class ImportItem(_Strict):
    """Row hashes aren't exported: they include the account's id, which a restore changes."""

    account: str
    source: str
    first_date: date
    last_date: date
    balance_misses: list[date]
    closing_balance: str | None
    balance_date: date | None  # the account's balance this import recorded or took over
    created_at: datetime
    rows: list[RowItem]
    balance_offers: list[BalanceOfferItem] = []  # #180; missing from older version 3 files
    fund_rows: list[FundRowItem] = []  # version 6 on; an import has these or `rows`


class ExportFile(_Strict):
    format: Literal["fullscope"]
    version: Literal[1, 2, 3, 4, 5, 6]
    exported_at: datetime
    base_currency: str | None
    accounts: list[AccountItem]
    rates: list[RateItem]
    categories: list[CategoryItem] | None = None  # version 2 only
    entries: list[EntryItem] | None = None  # version 2 on, by date then the order added
    imports: list[ImportItem] | None = None  # version 3 on, oldest first
    rules: list[RuleItem] | None = None  # version 3 on, in order
    closed_through: date | None = None  # version 3 on, where it's required even when null
    budget_limits: list[LimitItem] | None = None  # version 4 on, by target, then month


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
    entries, index = _entry_items(db)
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
                isin=a.isin,
                units=a.units,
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
        entries=entries,
        imports=_import_items(db, index),
        rules=[
            RuleItem(text=r.text, category=_category_ref(db.get_one(Category, r.category_id)))
            for r in rules_service.list_rules(db)
        ],
        closed_through=closing_service.closed_through(db),
        budget_limits=_limit_items(db),
    )


def _limit_items(db: Session) -> list[LimitItem]:
    base = db.scalar(select(BaseCurrency.code))
    return [
        LimitItem(
            category=None
            if limit.category_id is None
            else _category_ref(db.get_one(Category, limit.category_id)),
            line=limit.line,
            month=limit.month.strftime("%Y-%m"),
            amount=None
            if limit.amount_minor is None or base is None
            else format_amount(limit.amount_minor, MINOR_UNITS[base]),
        )
        for limit in budgets_service.list_limits(db)
    ]


def _entry_items(db: Session) -> tuple[list[EntryItem], dict[int, int]]:
    """The entries, and each one's index among them by id."""
    entries = list(
        db.scalars(
            select(Entry).options(selectinload(Entry.postings)).order_by(Entry.date, Entry.id)
        )
    )
    # The earlier half of money in transit comes first: its date is earlier.
    index = {e.id: i for i, e in enumerate(entries)}
    items = [
        EntryItem(
            date=e.date,
            template=Template(e.template),
            note=e.note,
            postings=[_posting_item(db, p) for p in sorted(e.postings, key=lambda p: p.id)],
            transit_of=None if e.transit_of_id is None else index[e.transit_of_id],
        )
        for e in entries
    ]
    return items, index


def _import_items(db: Session, entry_index: dict[int, int]) -> list[ImportItem]:
    batches = list(
        db.scalars(
            select(ImportBatch)
            .options(selectinload(ImportBatch.rows), selectinload(ImportBatch.fund_rows))
            .order_by(ImportBatch.created_at, ImportBatch.id)
        )
    )
    # A conflict points to an earlier row, by [import, row] index.
    where = {row.id: (i, j) for i, b in enumerate(batches) for j, row in enumerate(b.rows)}
    items: list[ImportItem] = []
    for b in batches:
        account = db.get_one(Account, b.account_id)
        units = MINOR_UNITS[account.currency]
        balance = None if b.balance_id is None else db.get_one(Balance, b.balance_id)
        closing = b.closing_balance_minor
        rows = [
            RowItem(
                date=r.date,
                value_date=r.value_date,
                label=r.label,
                extra=r.extra,
                amount=format_amount(r.amount_minor, units),
                balance=format_amount(r.balance_minor, units),
                repeat=repeat_of(b.account_id, _staged(r), r.hash),
                entry=None if r.entry_id is None else entry_index[r.entry_id],
                linked=r.linked,
                skipped=r.skipped,
                conflict_with=None if r.conflict_with_id is None else where[r.conflict_with_id],
            )
            for r in b.rows
        ]
        items.append(
            ImportItem(
                account=account.name,
                source=b.source,
                first_date=b.first_date,
                last_date=b.last_date,
                balance_misses=[date.fromisoformat(d) for d in b.balance_misses],
                closing_balance=None if closing is None else format_amount(closing, units),
                balance_date=None if balance is None else balance.date,
                created_at=b.created_at,
                rows=rows,
                balance_offers=[
                    BalanceOfferItem(
                        date=date.fromisoformat(o["date"]),
                        recorded=format_amount(o["recorded_minor"], units),
                        file=format_amount(o["file_minor"], units),
                        status=o["status"],
                    )
                    for o in b.balance_offers
                ],
                fund_rows=[_fund_row_item(r, account.currency, entry_index) for r in b.fund_rows],
            )
        )
    return items


def _fund_row_item(r: StagedFundRow, currency: str, entry_index: dict[int, int]) -> FundRowItem:
    return FundRowItem(
        operation_date=r.operation_date,
        settlement_date=r.settlement_date,
        order_number=r.order_number,
        market=r.market,
        kind=r.kind,
        isin=r.isin,
        fund=r.fund,
        units=r.units,
        currency=currency,
        price=r.price,
        amount=format_amount(r.amount_minor, MINOR_UNITS[currency]),
        skipped=r.skipped,
        entries=[FundLinkItem(entry=entry_index[k.entry_id], linked=k.linked) for k in r.links],
    )


def _staged(r: ImportRow) -> StagedRow:
    return StagedRow(r.date, r.value_date, r.label, r.extra, r.amount_minor, r.balance_minor)


def _category_ref(c: Category) -> CategoryRef:
    return CategoryRef(default_key=c.default_key) if c.default_key else CategoryRef(name=c.name)


def _posting_item(db: Session, p: Posting) -> PostingItem:
    item = PostingItem(
        system_code=p.system_code,
        currency=p.currency,
        amount=format_amount(p.amount_minor, MINOR_UNITS[p.currency]),
    )
    if p.account_id is not None:
        item.account = db.get_one(Account, p.account_id).name
    if p.category_id is not None:
        item.category = _category_ref(db.get_one(Category, p.category_id))
    if p.fund_account_id is not None:
        item.fund = db.get_one(Account, p.fund_account_id).name
    return item


def parse(data: Any) -> ExportFile:
    """Check the format and version first, for a clear message, then the whole file."""
    fields = cast(dict[str, Any], data) if isinstance(data, dict) else {}
    if fields.get("format") != FORMAT:
        raise InvalidImport("Not a Fullscope export file.")
    version = fields.get("version")
    # type() and not isinstance(): true is an int in Python, and Pydantic takes true or 1.0 as 1.
    if type(version) is not int:
        raise InvalidImport("version: Input should be 1, 2, 3, 4, 5 or 6")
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
    if file.version >= 2 and not all(has_journal):
        raise InvalidImport(f"version: a version {file.version} file needs categories and entries.")
    has_imports = (
        file.imports is not None,
        file.rules is not None,
        "closed_through" in file.model_fields_set,
    )
    if file.version < 3 and any(has_imports):
        raise InvalidImport(
            f"version: a version {file.version} file has no imports, rules or closed_through."
        )
    if file.version >= 3 and not all(has_imports):
        raise InvalidImport(
            f"version: a version {file.version} file needs imports, rules and closed_through."
        )
    if file.version < 4 and file.budget_limits is not None:
        raise InvalidImport(f"version: a version {file.version} file has no budget_limits.")
    if file.version >= 4 and file.budget_limits is None:
        raise InvalidImport(f"version: a version {file.version} file needs budget_limits.")
    if file.version < 5 and _has_version_5_fields(file):
        raise InvalidImport(f"version: a version {file.version} file has no isin, units or fund.")
    if file.version < 6 and any("fund_rows" in i.model_fields_set for i in file.imports or []):
        raise InvalidImport(f"version: a version {file.version} file has no fund_rows.")
    return file


def _has_version_5_fields(file: ExportFile) -> bool:
    """Even a null counts: an older file has no such field."""
    accounts = ({"isin", "units"} & a.model_fields_set for a in file.accounts)
    postings = ("fund" in p.model_fields_set for e in file.entries or [] for p in e.postings)
    return any(accounts) or any(postings)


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
        account = Account(
            type=item.type,
            currency=_currency(item.currency, where),
            isin=item.isin,
            units=item.units,
            created_at=now,
        )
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

    _write_imports(db, data.imports or [], written)
    _write_rules(db, data.rules or [], now)
    _write_limits(db, data.budget_limits or [], base)
    # The file is the whole state: a closed date left on this install goes.
    db.execute(delete(MonthClose))
    if data.closed_through is not None:
        if not closing_core.is_month_end(data.closed_through):
            raise InvalidImport("closed_through: must be the last day of a month.")
        db.add(MonthClose(id=1, closed_through=data.closed_through))


def _amount(text: str, currency: str, where: str) -> int:
    try:
        return parse_amount(text, MINOR_UNITS[currency])
    except InvalidAmount as e:
        raise InvalidImport(f"{where}: {e}") from e


def _write_imports(db: Session, items: list[ImportItem], entries: list[Entry]) -> None:
    """Hashes are made again with the new account ids and each row's `repeat`, so a file
    already imported stays imported (#155)."""
    written: list[list[ImportRow]] = []
    for i, item in enumerate(items):
        where = f"imports.{i}"
        account = db.scalar(select(Account).where(Account.name == item.account))
        if account is None:
            raise InvalidImport(f"{where}: no account named {item.account!r}.")
        if item.source not in (*SOURCES, FUND_SOURCE):
            raise InvalidImport(f"{where}.source: unknown source {item.source!r}.")
        if item.rows if item.source == FUND_SOURCE else item.fund_rows:
            raise InvalidImport(f"{where}: rows of the wrong kind for {item.source!r}.")
        balance_id = None
        if item.balance_date is not None:
            balance_id = db.scalar(
                select(Balance.id).where(
                    Balance.account_id == account.id, Balance.date == item.balance_date
                )
            )
            if balance_id is None:
                raise InvalidImport(f"{where}.balance_date: no balance on {item.balance_date}.")
        currency = account.currency
        staged = [
            StagedRow(
                date=r.date,
                value_date=r.value_date,
                label=r.label,
                extra=r.extra,
                amount_minor=_amount(r.amount, currency, f"{where}.rows.{j}.amount"),
                balance_minor=_amount(r.balance, currency, f"{where}.rows.{j}.balance"),
            )
            for j, r in enumerate(item.rows)
        ]
        closing = item.closing_balance
        batch = ImportBatch(
            account_id=account.id,
            source=item.source,
            first_date=item.first_date,
            last_date=item.last_date,
            balance_misses=[d.isoformat() for d in item.balance_misses],
            closing_balance_minor=None
            if closing is None
            else _amount(closing, currency, f"{where}.closing_balance"),
            balance_id=balance_id,
            balance_offers=[
                {
                    "date": o.date.isoformat(),
                    "recorded_minor": _amount(o.recorded, currency, f"{where}.balance_offers.{k}"),
                    "file_minor": _amount(o.file, currency, f"{where}.balance_offers.{k}"),
                    "status": o.status,
                }
                for k, o in enumerate(item.balance_offers)
            ],
            created_at=item.created_at,
            fund_rows=[
                _fund_row(db, r, j, account, entries, f"{where}.fund_rows.{j}")
                for j, r in enumerate(item.fund_rows)
            ],
        )
        for j, (r, row) in enumerate(zip(item.rows, staged, strict=True)):
            entry = None
            if r.entry is not None:
                entry = entries[r.entry] if 0 <= r.entry < len(entries) else None
                # Undo deletes the entry a row made: it must be one on this account.
                if entry is None or all(p.account_id != account.id for p in entry.postings):
                    raise InvalidImport(
                        f"{where}.rows.{j}.entry: not an entry on {account.name!r}."
                    )
            batch.rows.append(
                ImportRow(
                    position=j,
                    date=row.date,
                    value_date=row.value_date,
                    label=row.label,
                    extra=row.extra,
                    amount_minor=row.amount_minor,
                    balance_minor=row.balance_minor,
                    hash=row_hash(account.id, row, r.repeat),
                    entry_id=None if entry is None else entry.id,
                    linked=r.linked,
                    skipped=r.skipped,
                )
            )
        db.add(batch)
        try:
            db.flush()  # gives the rows their ids, for the conflicts below
        except IntegrityError as e:
            raise InvalidImport(f"{where}: a row another import already has.") from e
        written.append(batch.rows)
        for j, r in enumerate(item.rows):
            if r.conflict_with is not None:
                a, b = r.conflict_with
                if not (0 <= a < i and 0 <= b < len(written[a])) and not (a == i and 0 <= b < j):
                    raise InvalidImport(f"{where}.rows.{j}.conflict_with: not an earlier row.")
                batch.rows[j].conflict_with_id = written[a][b].id


def _fund_row(
    db: Session,
    item: FundRowItem,
    position: int,
    account: Account,
    entries: list[Entry],
    where: str,
) -> StagedFundRow:
    if item.currency != account.currency:
        raise InvalidImport(f"{where}.currency: not {account.name!r}'s currency.")
    amount_minor = _amount(item.amount, account.currency, f"{where}.amount")
    if amount_minor <= 0:
        raise InvalidImport(f"{where}.amount: must be more than 0.")
    if Decimal(item.units) == 0:
        raise InvalidImport(f"{where}.units: must be more than 0.")
    links: list[FundRowEntry] = []
    for link in item.entries:
        entry = entries[link.entry] if 0 <= link.entry < len(entries) else None
        # Undo deletes the entry a row made: it must be one on a fund.
        if entry is None or not any(_is_fund(db, p.account_id) for p in entry.postings):
            raise InvalidImport(f"{where}.entries: not an entry on a fund or pension plan.")
        links.append(FundRowEntry(entry_id=entry.id, linked=link.linked))
    return StagedFundRow(
        position=position,
        operation_date=item.operation_date,
        settlement_date=item.settlement_date,
        order_number=item.order_number,
        market=item.market,
        kind=item.kind,
        isin=item.isin,
        fund=item.fund,
        units=item.units,
        price=item.price,
        amount_minor=amount_minor,
        skipped=item.skipped,
        links=links,
    )


def _is_fund(db: Session, account_id: int | None) -> bool:
    return account_id is not None and db.get_one(Account, account_id).type in FUNDS


def _write_rules(db: Session, items: list[RuleItem], now: datetime) -> None:
    db.execute(delete(CategoryRule))  # the file is the whole state
    for i, item in enumerate(items):
        where = f"rules.{i}"
        category_id = _category_id(db, item.category, where)
        try:
            # A hidden category is fine: it was chosen before it was hidden.
            text = rules_service.check_rule(db, item.text, category_id, category_id)
        except rules_service.InvalidRule as e:
            raise InvalidImport(f"{where}: {e}") from e
        db.add(CategoryRule(position=i, text=text, category_id=category_id, created_at=now))


def _write_limits(db: Session, items: list[LimitItem], base: str | None) -> None:
    db.execute(delete(BudgetLimit))  # the file is the whole state
    seen: set[tuple[int | None, str | None, str]] = set()
    for i, item in enumerate(items):
        where = f"budget_limits.{i}"
        if base is None:
            raise InvalidImport(f"{where}: a budget limit needs a base currency.")
        category_id = None if item.category is None else _category_id(db, item.category, where)
        target = budgets_core.Target(category_id, item.line)
        try:
            minor = budgets_service.check_limit(db, target, item.amount, base)
        except budgets_service.InvalidLimit as e:
            raise InvalidImport(f"{where}: {e}") from e
        if (category_id, item.line, item.month) in seen:
            raise InvalidImport(f"{where}: a second limit for the same target and month.")
        seen.add((category_id, item.line, item.month))
        month = date.fromisoformat(f"{item.month}-01")
        db.add(
            BudgetLimit(category_id=category_id, line=item.line, month=month, amount_minor=minor)
        )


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
    fund = None
    if p.fund is not None:
        fund = db.scalar(select(Account).where(Account.name == p.fund))
        if fund is None or fund.type not in FUNDS:
            raise InvalidImport(f"{where}: no fund or pension plan named {p.fund!r}.")
    return NewPosting(
        currency,
        minor,
        account_currency=None if account is None else account.currency,
        system_code=p.system_code,
        category_id=None if p.category is None else _category_id(db, p.category, where),
        account_id=None if account is None else account.id,
        fund_account_id=None if fund is None else fund.id,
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
        entries_service.check_people(db, form)
        entries_service.check_funds(db, form)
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
            fund_account_id=p.fund_account_id,
        )
        for p in new
    )
    db.add(entry)
    db.flush()  # entries on the same date keep the file's order
    return entry
