from datetime import date
from decimal import Decimal

from fullscope.accounts.core import AccountType
from fullscope.networth.core import AccountData, Group, allocation, net_worth

ON = date(2026, 1, 31)
T = AccountType


def account(
    account_id: int, account_type: AccountType, minor: int, currency: str = "EUR"
) -> AccountData:
    return AccountData(
        id=account_id,
        name=f"Account {account_id}",
        type=account_type,
        currency=currency,
        balances=[(ON, minor)],
    )


def groups(accounts: list[AccountData], rates: dict[str, list[tuple[date, str]]] | None = None):
    result = allocation(ON, "EUR", accounts, rates or {})
    return result.assets, result.liabilities


def test_nothing_recorded_has_no_groups() -> None:
    assert groups([]) == ([], [])


def test_groups_by_type_with_shares_largest_first() -> None:
    assets, _ = groups([account(1, T.INVESTMENT, 40000), account(2, T.CASH, 60000)])
    assert assets == [
        Group(T.CASH, 60000, Decimal("60.0"), ["Account 2"]),
        Group(T.INVESTMENT, 40000, Decimal("40.0"), ["Account 1"]),
    ]


def test_accounts_of_one_type_are_summed_and_named() -> None:
    assets, _ = groups([account(2, T.CASH, 200), account(1, T.CASH, 100)])
    assert assets == [Group(T.CASH, 300, Decimal("100.0"), ["Account 1", "Account 2"])]


def test_liabilities_are_their_own_side() -> None:
    assets, liabilities = groups([account(1, T.MORTGAGE, 30000)])
    mortgage = Group(T.MORTGAGE, 30000, Decimal("100.0"), ["Account 1"])
    assert (assets, liabilities) == ([], [mortgage])


def test_shares_are_not_forced_to_add_up_to_100() -> None:
    assets, _ = groups(
        [account(1, T.CASH, 100), account(2, T.PENSION, 100), account(3, T.PROPERTY, 100)]
    )
    assert [g.share for g in assets] == [Decimal("33.3")] * 3


def test_shares_round_half_away_from_zero() -> None:
    assets, _ = groups([account(1, T.CASH, 200), account(2, T.PENSION, 100)])
    assert [g.share for g in assets] == [Decimal("66.7"), Decimal("33.3")]
    # 15 / 16 = 93.75 % -> 93.8 and 1 / 16 = 6.25 % -> 6.3: ties go away from zero.
    assets, _ = groups([account(1, T.CASH, 15), account(2, T.PENSION, 1)])
    assert [g.share for g in assets] == [Decimal("93.8"), Decimal("6.3")]


def test_a_tiny_negative_share_is_zero_not_minus_zero() -> None:
    assets, _ = groups([account(1, T.CASH, 1000000), account(2, T.INVESTMENT, -1)])
    assert [str(g.share) for g in assets] == ["100.0", "0.0"]


def test_a_side_totalling_zero_has_no_shares() -> None:
    assets, _ = groups([account(1, T.CASH, 10000), account(2, T.INVESTMENT, -10000)])
    assert [g.share for g in assets] == [None, None]


def test_foreign_accounts_use_the_converted_value_or_are_left_out() -> None:
    usd = account(2, T.INVESTMENT, 10000, currency="USD")
    assets, _ = groups([account(1, T.CASH, 10000), usd], {"USD": [(ON, "0.5")]})
    assert [(g.value_minor, g.share) for g in assets] == [
        (10000, Decimal("66.7")),
        (5000, Decimal("33.3")),
    ]
    result = allocation(ON, "EUR", [account(1, T.CASH, 10000), usd], {})
    assert [g.accounts for g in result.assets] == [["Account 1"]]
    assert result.incomplete == ["USD"]


def test_sides_add_up_to_net_worth() -> None:
    accounts = [
        account(1, T.CASH, 12345),
        account(2, T.INVESTMENT, 10001, currency="USD"),
        account(3, T.MORTGAGE, 5000),
        account(4, T.LOAN, 777),
    ]
    rates = {"USD": [(ON, "0.9333")]}
    result = allocation(ON, "EUR", accounts, rates)
    totals = net_worth(ON, "EUR", accounts, rates)
    assert sum(g.value_minor for g in result.assets) == totals.assets_minor
    assert sum(g.value_minor for g in result.liabilities) == totals.liabilities_minor


def test_money_in_transit_in_two_currencies_is_named_once() -> None:
    def transit(currency: str) -> AccountData:
        return AccountData(None, None, T.CASH, currency, [], [(ON, 5000)])

    rates = {"USD": [(ON, "0.90")]}
    [cash], _ = groups([account(1, T.CASH, 1000), transit("EUR"), transit("USD")], rates)
    assert (cash.value_minor, cash.accounts) == (1000 + 5000 + 4500, ["Account 1", None])
