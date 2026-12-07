"""List, add, change, reorder and delete category rules (#136)."""

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from fullscope.categories.models import Category
from fullscope.rules.models import CategoryRule

TEXT_MAX = 100


class InvalidRule(Exception):
    pass


class NotFound(Exception):
    pass


def list_rules(db: Session) -> list[CategoryRule]:
    return list(db.scalars(select(CategoryRule).order_by(CategoryRule.position)))


def _get(db: Session, rule_id: int) -> CategoryRule:
    rule = db.get(CategoryRule, rule_id)
    if rule is None:
        raise NotFound
    return rule


def check_rule(db: Session, text: str, category_id: int, kept_category_id: int | None) -> str:
    """A hidden category is refused only when it's newly chosen, as for entries."""
    text = text.strip()
    if not text:
        raise InvalidRule("Enter the text to look for.")
    if len(text) > TEXT_MAX:
        raise InvalidRule(f"A rule's text has {TEXT_MAX} characters at most.")
    category = db.get(Category, category_id)
    if category is None:
        raise InvalidRule("No such category.")
    if category.hidden and category.id != kept_category_id:
        raise InvalidRule("This category is hidden.")
    return text


def add_rule(
    db: Session, text: str, category_id: int, before_id: int | None = None
) -> CategoryRule:
    """A new rule goes last, or just before rule `before_id` when that rule still exists
    (a correction of what it suggested must win over it)."""
    text = check_rule(db, text, category_id, None)
    before = db.get(CategoryRule, before_id) if before_id is not None else None
    if before is not None:
        position = before.position
        db.execute(
            update(CategoryRule)
            .where(CategoryRule.position >= position)
            .values(position=CategoryRule.position + 1)
        )
    else:
        last = db.scalar(select(func.max(CategoryRule.position)))
        position = (last + 1) if last is not None else 0
    rule = CategoryRule(
        position=position,
        text=text,
        category_id=category_id,
        created_at=datetime.now(UTC),
    )
    db.add(rule)
    db.commit()
    return rule


def change_rule(db: Session, rule_id: int, text: str, category_id: int) -> CategoryRule:
    rule = _get(db, rule_id)
    rule.text = check_rule(db, text, category_id, rule.category_id)
    rule.category_id = category_id
    db.commit()
    return rule


def reorder(db: Session, rule_ids: Sequence[int]) -> list[CategoryRule]:
    """`rule_ids` lists every rule once, in its new order."""
    rules = {rule.id: rule for rule in list_rules(db)}
    if sorted(rule_ids) != sorted(rules):
        raise InvalidRule("List every rule once.")
    for position, rule_id in enumerate(rule_ids):
        rules[rule_id].position = position
    db.commit()
    return list_rules(db)


def delete_rule(db: Session, rule_id: int) -> None:
    db.delete(_get(db, rule_id))
    db.commit()
