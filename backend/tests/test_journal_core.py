import pytest

from fullscope.accounts.core import AccountType, kind_of
from fullscope.journal.chart import system_account_of
from fullscope.journal.core import InvalidEntry, NewPosting, check_entry


def bank(amount_minor: int, currency: str = "EUR") -> NewPosting:
    """A posting to a user's account held in `currency`."""
    return NewPosting(currency=currency, amount_minor=amount_minor, account_currency=currency)


def system(code: str, amount_minor: int, currency: str = "EUR") -> NewPosting:
    return NewPosting(currency=currency, amount_minor=amount_minor, system_code=code)


def test_balanced_entry_is_valid() -> None:
    check_entry([bank(1234), system("629.EF", -1234)])


def test_unbalanced_entry_names_the_currency_and_the_difference() -> None:
    with pytest.raises(InvalidEntry, match=r"EUR.*0\.04"):
        check_entry([bank(1234), system("629.EF", -1230)])


def test_one_posting_is_rejected() -> None:
    with pytest.raises(InvalidEntry):
        check_entry([bank(0)])


def test_zero_posting_is_rejected() -> None:
    with pytest.raises(InvalidEntry):
        check_entry([bank(1234), system("629.EF", -1234), system("629.EF", 0)])


def test_cross_currency_transfer_balances_through_exchange_accounts() -> None:
    # ADR-0021's example: 900.00 EUR converted to 1,000.00 USD.
    legs = [bank(-90000), system("135.EUR", 90000), bank(100000, "USD")]
    check_entry([*legs, system("135.USD", -100000, "USD")])
    with pytest.raises(InvalidEntry):
        check_entry([bank(-90000), bank(100000, "USD")])


def test_posting_to_an_account_in_another_currency_is_rejected() -> None:
    wrong = NewPosting(currency="USD", amount_minor=100, account_currency="EUR")
    with pytest.raises(InvalidEntry):
        check_entry([wrong, bank(-100, "USD")])


def test_posting_to_an_exchange_account_in_another_currency_is_rejected() -> None:
    with pytest.raises(InvalidEntry):
        check_entry([bank(100), system("135.USD", -100, "EUR")])


def test_categories_and_other_system_accounts_take_any_currency() -> None:
    check_entry([bank(500, "USD"), system("629.EF", -500, "USD")])


def test_unknown_system_code_is_rejected() -> None:
    with pytest.raises(InvalidEntry):
        check_entry([bank(100), system("999", -100)])


def test_unknown_currency_is_rejected() -> None:
    with pytest.raises(InvalidEntry):
        check_entry([bank(100, "XXX"), system("629.EF", -100, "XXX")])


def test_amount_over_the_balance_limit_is_rejected() -> None:
    too_large = 10**15 + 1  # balances accept 10^15 minor units at most
    with pytest.raises(InvalidEntry):
        check_entry([bank(too_large), system("629.EF", -too_large)])
    check_entry([bank(10**15), system("629.EF", -(10**15))])


@pytest.mark.parametrize("account_type", list(AccountType))
def test_each_account_type_maps_to_a_system_account_of_the_same_kind(
    account_type: AccountType,
) -> None:
    if account_type == AccountType.PERSON:  # 552 is two-way: an asset or a liability by sign
        assert system_account_of(account_type).code == "552"
        assert system_account_of(account_type).kind == "two_way"
        return
    assert system_account_of(account_type).kind == kind_of(account_type)
