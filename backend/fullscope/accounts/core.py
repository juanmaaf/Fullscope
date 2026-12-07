"""Account types. The type decides whether an account is an asset or a liability."""

from enum import StrEnum


class Kind(StrEnum):
    ASSET = "asset"
    LIABILITY = "liability"


class AccountType(StrEnum):
    CASH = "cash"
    WALLET = "wallet"
    INVESTMENT = "investment"
    PROPERTY = "property"
    PENSION = "pension"
    VEHICLE = "vehicle"
    OTHER_ASSET = "other_asset"
    LOAN = "loan"
    MORTGAGE = "mortgage"
    CREDIT_CARD = "credit_card"
    OTHER_LIABILITY = "other_liability"


_LIABILITIES = {
    AccountType.LOAN,
    AccountType.MORTGAGE,
    AccountType.CREDIT_CARD,
    AccountType.OTHER_LIABILITY,
}


def kind_of(account_type: AccountType) -> Kind:
    return Kind.LIABILITY if account_type in _LIABILITIES else Kind.ASSET
