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
    PERSON = "person"  # 552: they owe you when positive, you owe them when negative (ADR-0024)
    LOAN = "loan"
    MORTGAGE = "mortgage"
    CREDIT_CARD = "credit_card"
    OTHER_LIABILITY = "other_liability"


# Funds and pension plans: value, cost and unrealised gain per fund (ADR-0018).
FUNDS = {AccountType.INVESTMENT, AccountType.PENSION}
# A fund's reference data, as text (ADR-0018).
ISIN_PATTERN = r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$"
UNITS_PATTERN = r"^[0-9]{1,18}(\.[0-9]{1,12})?$"

_LIABILITIES = {
    AccountType.LOAN,
    AccountType.MORTGAGE,
    AccountType.CREDIT_CARD,
    AccountType.OTHER_LIABILITY,
}


def kind_of(account_type: AccountType) -> Kind:
    """How postings change the amount. A person's change as an asset's do; net worth puts a
    person on the side its sign says (networth.core.side, ADR-0024)."""
    return Kind.LIABILITY if account_type in _LIABILITIES else Kind.ASSET
