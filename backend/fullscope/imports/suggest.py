"""What a staged row probably is (#136, ADR-0019). Pure: the service passes in the data.

In order: your rules (first match wins), built-in label rules, same as last time, none.
A matched own transfer (#137, match.py) comes before all of these.
Bizum rows never get a suggestion: they always need review. No machine learning.
"""

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from fullscope.entries.core import Template

if TYPE_CHECKING:
    from fullscope.imports.match import Leg

# Built-in label rules: a whole word in the bank's text -> a default category's key.
BUILT_IN = (
    ("NOMINA", "salary"),
    ("COMISION", "bank_fees"),
    ("FEE", "bank_fees"),  # Revolut's fee rows (#179)
    ("INTERESES", "interest"),
    ("IBI", "local_taxes"),
)

Source = Literal["transfer_match", "rule", "built_in", "last_time"]


@dataclass(frozen=True)
class CategoryRef:
    id: int
    expense: bool  # an expense category; otherwise income


@dataclass(frozen=True)
class Rule:
    """One of the user's rules, in their order."""

    id: int
    text: str
    category: CategoryRef


@dataclass(frozen=True)
class Last:
    """The latest confirmed row of the same account with the same label."""

    template: Template
    category: CategoryRef | None
    to_account_id: int | None  # a transfer's other account


@dataclass(frozen=True)
class Suggestion:
    template: Template
    category_id: int | None
    to_account_id: int | None
    source: Source
    rule_id: int | None  # source "rule"
    rule_text: str | None  # source "rule" or "built_in"
    pair: Leg | None = None  # source "transfer_match": the other leg


def _fold(text: str) -> str:
    """Ignoring case and accents: "Nómina" and "NOMINA" match."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def is_bizum(label: str) -> bool:
    return "bizum" in _fold(label)


def _fit(category: CategoryRef, money_in: bool) -> Template | None:
    """The kind of entry a category gives a row of this sign, if any."""
    if category.expense:
        return Template.REFUND if money_in else Template.EXPENSE
    return Template.INCOME if money_in else None


def suggest(
    label: str,
    extra: str,
    amount_minor: int,
    rules: Sequence[Rule],
    built_in: Mapping[str, CategoryRef],
    last: Last | None,
) -> Suggestion | None:
    """`built_in` maps each default category's key to it, leaving out hidden or deleted ones."""
    if is_bizum(label):
        return None
    text, money_in = _fold(f"{label} {extra}"), amount_minor > 0
    for rule in rules:
        template = _fit(rule.category, money_in)
        if template and _fold(rule.text) in text:
            return Suggestion(template, rule.category.id, None, "rule", rule.id, rule.text)
    for word, key in BUILT_IN:
        category = built_in.get(key)
        template = category and _fit(category, money_in)
        if category and template and re.search(rf"\b{_fold(word)}\b", text):
            return Suggestion(template, category.id, None, "built_in", None, word)
    if last is None:
        return None
    if last.template == Template.TRANSFER:
        return Suggestion(Template.TRANSFER, None, last.to_account_id, "last_time", None, None)
    template = last.category and _fit(last.category, money_in)
    if last.category and template:
        return Suggestion(template, last.category.id, None, "last_time", None, None)
    return None
