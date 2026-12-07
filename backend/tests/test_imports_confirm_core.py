"""A staged row and the user's choice become an entry form (#135). Pure, no database."""

import pytest

from fullscope.entries.core import AccountRef, Form, Template
from fullscope.imports.core import InvalidImport, form_for

BANK = AccountRef(1, "EUR")
SAVINGS = AccountRef(2, "EUR")
DOLLARS = AccountRef(3, "USD")
GROCERIES, SALARY = 10, 20


# 1-2. The amount's sign picks the side; the entry carries its absolute value
def test_a_negative_row_as_an_expense() -> None:
    form = form_for(-1250, BANK, Template.EXPENSE, GROCERIES)
    assert form == Form(Template.EXPENSE, BANK, 1250, GROCERIES)


@pytest.mark.parametrize("template", [Template.INCOME, Template.REFUND])
def test_a_positive_row_as_income_or_refund(template: Template) -> None:
    assert form_for(10000, BANK, template, SALARY) == Form(template, BANK, 10000, SALARY)


# 3. Wrong sign for the template
@pytest.mark.parametrize(
    ("amount", "template"),
    [(500, Template.EXPENSE), (-500, Template.INCOME), (-500, Template.REFUND)],
)
def test_the_wrong_sign_for_the_template_is_refused(amount: int, template: Template) -> None:
    with pytest.raises(InvalidImport):
        form_for(amount, BANK, template, GROCERIES)


# 4. Transfers: the sign says which way the money went
def test_a_negative_row_transfers_out_to_the_chosen_account() -> None:
    form = form_for(-5000, BANK, Template.TRANSFER, to=SAVINGS)
    assert form == Form(Template.TRANSFER, BANK, 5000, None, SAVINGS)


def test_a_positive_row_transfers_in_from_the_chosen_account() -> None:
    form = form_for(5000, BANK, Template.TRANSFER, to=SAVINGS)
    assert form == Form(Template.TRANSFER, SAVINGS, 5000, None, BANK)


def test_a_transfer_needs_an_account_in_the_same_currency() -> None:
    with pytest.raises(InvalidImport):
        form_for(-5000, BANK, Template.TRANSFER, to=DOLLARS)
    with pytest.raises(InvalidImport):
        form_for(-5000, BANK, Template.TRANSFER)


def test_a_zero_row_is_refused() -> None:
    with pytest.raises(InvalidImport):
        form_for(0, BANK, Template.EXPENSE, GROCERIES)


@pytest.mark.parametrize(
    "template", [Template.ADJUSTMENT, Template.TRANSIT_OUT, Template.TRANSIT_IN]
)
def test_templates_a_row_cant_become_are_refused(template: Template) -> None:
    with pytest.raises(InvalidImport, match="can't become"):
        form_for(-1250, BANK, template, GROCERIES)
