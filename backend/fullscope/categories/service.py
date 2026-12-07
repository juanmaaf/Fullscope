"""List, add, change, merge and delete categories (ADR-0016)."""

from datetime import UTC, date, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from fullscope.categories.models import Category
from fullscope.closing import service as closing
from fullscope.journal.chart import CATEGORY_PARENTS
from fullscope.journal.models import Entry, Posting
from fullscope.rules.models import CategoryRule

NAME_MAX = 100


class InvalidCategory(Exception):
    pass


class DuplicateName(Exception):
    pass


class NotFound(Exception):
    pass


class HasPostings(Exception):
    pass


def list_categories(db: Session) -> list[tuple[Category, int]]:
    """Every category, hidden ones included, with how many postings it has."""
    rows = db.execute(
        select(Posting.category_id, func.count())
        .where(Posting.category_id.is_not(None))
        .group_by(Posting.category_id)
    )
    counts = {category_id: count for category_id, count in rows}
    categories = db.scalars(select(Category).order_by(Category.parent_code, Category.id))
    return [(c, counts.get(c.id, 0)) for c in categories]


def posting_count(db: Session, category_id: int) -> int:
    count = select(func.count()).where(Posting.category_id == category_id)
    return db.scalar(count) or 0


def set_name(db: Session, category: Category, name: str) -> None:
    name = name.strip()
    if not 1 <= len(name) <= NAME_MAX:
        raise InvalidCategory(f"Name must be 1 to {NAME_MAX} characters.")
    key = name.casefold()
    same = select(Category.id).where(Category.name_key == key, Category.id != category.id)
    if db.scalar(same) is not None:
        raise DuplicateName(f"A category named {name!r} already exists.")
    category.name, category.name_key = name, key


def check_parent(parent_code: str) -> None:
    if parent_code not in CATEGORY_PARENTS:
        raise InvalidCategory(f"{parent_code!r} can't hold categories.")


def create_category(db: Session, name: str, parent_code: str) -> Category:
    check_parent(parent_code)
    category = Category(parent_code=parent_code, hidden=False, created_at=datetime.now(UTC))
    set_name(db, category, name)
    db.add(category)
    db.commit()
    return category


def get_category(db: Session, category_id: int) -> Category:
    category = db.get(Category, category_id)
    if category is None:
        raise NotFound
    return category


def _posting_dates(db: Session, category_id: int) -> list[date]:
    query = select(Entry.date).join(Posting).where(Posting.category_id == category_id)
    return list(db.scalars(query))


def update_category(
    db: Session,
    category_id: int,
    name: str | None,
    parent_code: str | None,
    hidden: bool | None,
    confirmed: bool = False,
) -> Category:
    """Change the name, the parent (expense stays expense, income stays income) or hidden.

    A new parent moves the category's postings to another statement line, so one in a closed
    month needs the user's confirmation (#139).
    """
    category = get_category(db, category_id)
    if name is not None:
        set_name(db, category, name)
    if parent_code is not None:
        check_parent(parent_code)
        if CATEGORY_PARENTS[parent_code] != CATEGORY_PARENTS[category.parent_code]:
            raise InvalidCategory("An expense category stays an expense, and income stays income.")
        if parent_code != category.parent_code:
            closing.check_open(db, _posting_dates(db, category.id), confirmed)
        category.parent_code = parent_code
    if hidden is not None:
        category.hidden = hidden
    db.commit()
    return category


def merge_category(db: Session, category_id: int, into_id: int, confirmed: bool = False) -> None:
    """Re-point every posting to `into_id`, then delete the category, in one transaction.

    Postings in a closed month move too, so they need the user's confirmation (#139).
    """
    category, into = get_category(db, category_id), get_category(db, into_id)
    if category.id == into.id:
        raise InvalidCategory("Choose another category to merge into.")
    if CATEGORY_PARENTS[category.parent_code] != CATEGORY_PARENTS[into.parent_code]:
        raise InvalidCategory("Merge expenses into an expense, and income into income.")
    closing.check_open(db, _posting_dates(db, category.id), confirmed)
    db.execute(
        update(Posting).where(Posting.category_id == category.id).values(category_id=into.id)
    )
    db.execute(  # the category's rules too (#136)
        update(CategoryRule)
        .where(CategoryRule.category_id == category.id)
        .values(category_id=into.id)
    )
    db.delete(category)
    db.commit()


def delete_category(db: Session, category_id: int) -> None:
    category = get_category(db, category_id)
    if posting_count(db, category.id):
        raise HasPostings("This category has postings: merge it into another instead.")
    db.delete(category)
    db.commit()
