"""Suggestions for staged rows (#136): your rules, built-in rules, same as last time. Pure."""

import pytest

from fullscope.entries.core import Template
from fullscope.imports.suggest import (
    BUILT_IN,
    CategoryRef,
    Last,
    Rule,
    Suggestion,
    is_bizum,
    suggest,
)

GROCERIES = CategoryRef(10, expense=True)
FEES = CategoryRef(11, expense=True)
SALARY = CategoryRef(20, expense=False)
SHOP = Rule(1, "mercadona", GROCERIES)
BUILT_IN_FEES = {"bank_fees": FEES, "salary": SALARY}


def mine(rule: Rule) -> Suggestion:
    """What `rule` suggests for a money-out row."""
    return Suggestion(Template.EXPENSE, rule.category.id, None, "rule", rule.id, rule.text)


def pick(
    label: str,
    amount: int = -500,
    rules: list[Rule] | None = None,
    last: Last | None = None,
    extra: str = "",
) -> Suggestion | None:
    return suggest(label, extra, amount, rules or [], BUILT_IN_FEES, last)


# 1. Order: your rules, then built-in, then last time, then none
def test_your_rule_beats_a_built_in_one() -> None:
    mine = Rule(2, "comision", GROCERIES)
    assert pick("COMISION MANTENIMIENTO", rules=[mine]) == Suggestion(
        Template.EXPENSE, GROCERIES.id, None, "rule", 2, "comision"
    )


def test_a_built_in_rule_beats_last_time() -> None:
    last = Last(Template.EXPENSE, GROCERIES, None)
    assert pick("COMISION MANTENIMIENTO", last=last) == Suggestion(
        Template.EXPENSE, FEES.id, None, "built_in", None, "COMISION"
    )


def test_a_revolut_fee_row_is_suggested_as_bank_fees() -> None:
    assert pick("Fee", amount=-150, extra="Fake ATM") == Suggestion(
        Template.EXPENSE, FEES.id, None, "built_in", None, "FEE"
    )


def test_last_time_when_no_rule_matches() -> None:
    last = Last(Template.EXPENSE, GROCERIES, None)
    assert pick("SHOP FAKE", last=last) == Suggestion(
        Template.EXPENSE, GROCERIES.id, None, "last_time", None, None
    )


def test_nothing_matching_gives_none() -> None:
    assert pick("SHOP FAKE", rules=[SHOP]) is None


# 2. Your rules: first in order wins; case, accents, label or extra text
def test_the_first_matching_rule_wins() -> None:
    second = Rule(3, "merca", FEES)
    assert pick("MERCADONA 123", rules=[SHOP, second]) == mine(SHOP)
    assert pick("MERCADONA 123", rules=[second, SHOP]) == mine(second)


@pytest.mark.parametrize(
    ("label", "extra"),
    [("COMPRA MERCADONA", ""), ("compra mercadona", ""), ("COMPRA", "TARJ MERCADONA")],
)
def test_a_rule_ignores_case_and_looks_at_label_and_extra(label: str, extra: str) -> None:
    assert pick(label, rules=[SHOP], extra=extra) is not None


def test_accents_are_ignored() -> None:
    assert pick("NÓMINA ACME", amount=100000) == Suggestion(
        Template.INCOME, SALARY.id, None, "built_in", None, "NOMINA"
    )
    assert pick("CAFÉ", rules=[Rule(4, "cafe", GROCERIES)]) is not None


def test_built_in_rules_match_whole_words_only() -> None:
    assert pick("COMISIONES VARIAS") is None  # not the word COMISION
    assert pick("COMISION") is not None


# 3. The sign picks the kind
def test_an_expense_rule_on_money_in_suggests_a_refund() -> None:
    assert pick("MERCADONA DEVOLUCION", amount=500, rules=[SHOP]) == Suggestion(
        Template.REFUND, GROCERIES.id, None, "rule", 1, "mercadona"
    )


def test_an_income_rule_on_money_out_is_passed_over() -> None:
    salary = Rule(5, "acme", SALARY)
    shop = Rule(6, "acme", GROCERIES)
    assert pick("ACME", amount=-500, rules=[salary, shop]) == mine(shop)
    assert pick("ACME", amount=-500, rules=[salary]) is None


# 4. A built-in rule whose default category is gone or hidden is passed over
def test_a_built_in_rule_without_its_category_is_passed_over() -> None:
    assert suggest("COMISION", "", -500, [], {}, None) is None


# 5. Same as last time
def test_last_time_refits_the_category_to_the_sign() -> None:
    last = Last(Template.EXPENSE, GROCERIES, None)
    assert pick("SHOP", amount=500, last=last) == Suggestion(
        Template.REFUND, GROCERIES.id, None, "last_time", None, None
    )
    assert pick("SHOP", amount=-500, last=Last(Template.INCOME, SALARY, None)) is None


def test_last_time_keeps_a_transfer_and_its_other_account() -> None:
    last = Last(Template.TRANSFER, None, 7)
    assert pick("TRASPASO", amount=500, last=last) == Suggestion(
        Template.TRANSFER, None, 7, "last_time", None, None
    )


# 6. Bizum rows never get a suggestion
def test_bizum_gets_no_suggestion() -> None:
    assert is_bizum("BIZUM DE AMIGO")
    assert is_bizum("Bizum a amiga")
    assert not is_bizum("SHOP")
    last = Last(Template.EXPENSE, GROCERIES, None)
    assert pick("BIZUM MERCADONA", rules=[SHOP], last=last) is None


def test_the_built_in_list() -> None:
    assert BUILT_IN == (
        ("NOMINA", "salary"),
        ("COMISION", "bank_fees"),
        ("FEE", "bank_fees"),
        ("INTERESES", "interest"),
        ("IBI", "local_taxes"),
    )
