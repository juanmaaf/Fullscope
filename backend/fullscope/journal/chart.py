"""The fixed system accounts (ADR-0016). Their names live in the frontend's translations."""

from dataclasses import dataclass
from enum import StrEnum

from fullscope.accounts.core import AccountType
from fullscope.money.currencies import MINOR_UNITS


class Kind(StrEnum):
    ASSET = "asset"
    LIABILITY = "liability"
    TWO_WAY = "two_way"  # 552: an asset or a liability by its sign
    EQUITY = "equity"
    INCOME = "income"
    EXPENSE = "expense"


class Role(StrEnum):
    """How ADR-0015 explains a gap between two balances of a user's account."""

    WALLET = "wallet"  # cash spending
    DEPRECIATION = "depreciation"  # vehicle depreciation, from the first value (ADR-0022)
    VALUATION = "valuation"  # unrealised gains
    FLAGGED = "flagged"  # shown to the user


@dataclass(frozen=True)
class SystemAccount:
    code: str
    kind: Kind
    role: Role | None = None  # only accounts that hold the user's accounts have one


SYSTEM_ACCOUNTS = (
    SystemAccount("570", Kind.ASSET, Role.WALLET),  # Wallet
    SystemAccount("572", Kind.ASSET, Role.FLAGGED),  # Bank and broker cash
    SystemAccount("572.TR", Kind.ASSET),  # Money in transit (#138)
    SystemAccount("250", Kind.ASSET, Role.VALUATION),  # Funds, shares and ETFs
    SystemAccount("257", Kind.ASSET, Role.VALUATION),  # Pension plans
    SystemAccount("211", Kind.ASSET, Role.VALUATION),  # Home
    SystemAccount("218", Kind.ASSET, Role.DEPRECIATION),  # Vehicles
    SystemAccount("219", Kind.ASSET, Role.VALUATION),  # Other assets
    SystemAccount("170", Kind.LIABILITY, Role.FLAGGED),  # Mortgage and loans
    SystemAccount("520.TC", Kind.LIABILITY, Role.FLAGGED),  # Credit cards
    SystemAccount("521", Kind.LIABILITY, Role.FLAGGED),  # Other debts
    SystemAccount("552", Kind.TWO_WAY, Role.FLAGGED),  # Balances with people
    SystemAccount("102", Kind.EQUITY),  # Opening net worth
    SystemAccount("117", Kind.EQUITY),  # Unexplained changes
    SystemAccount("120", Kind.EQUITY),  # Accumulated savings
    SystemAccount("129", Kind.EQUITY),  # Savings this year
    SystemAccount("133", Kind.EQUITY),  # Unrealised gains
    SystemAccount("135", Kind.EQUITY),  # Exchange differences
    SystemAccount("7632", Kind.INCOME),  # Realised gains
    SystemAccount("6300", Kind.EXPENSE),  # Income tax withheld
    SystemAccount("629.EF", Kind.EXPENSE),  # Cash spending
    SystemAccount("681", Kind.EXPENSE),  # Vehicle depreciation (ADR-0022)
)
_BY_CODE = {account.code: account for account in SYSTEM_ACCOUNTS}

# The PGC 6/7 parents a category can sit under; the parent sets its statement line (ADR-0016).
CATEGORY_PARENTS = {
    "602": Kind.EXPENSE,  # Supplies
    "621": Kind.EXPENSE,  # Rent
    "622": Kind.EXPENSE,  # Repairs and maintenance
    "623": Kind.EXPENSE,  # Professional services
    "624": Kind.EXPENSE,  # Transport
    "625": Kind.EXPENSE,  # Insurance
    "626": Kind.EXPENSE,  # Bank fees
    "628": Kind.EXPENSE,  # Utilities
    "629": Kind.EXPENSE,  # Other services
    "631": Kind.EXPENSE,  # Other taxes
    "662": Kind.EXPENSE,  # Interest on debts
    "678": Kind.EXPENSE,  # Exceptional expenses
    "705": Kind.INCOME,  # Net salary (#118: a category, so it can be renamed or split)
    "740": Kind.INCOME,  # Public benefits
    "752": Kind.INCOME,  # Rental income
    "760": Kind.INCOME,  # Dividends
    "762": Kind.INCOME,  # Interest
    "778": Kind.INCOME,  # Exceptional income
}

# Between the two dates of an own transfer (#138): a system account, so it holds no balances.
TRANSIT = "572.TR"
# The default counter-account of an adjustment (ADR-0017).
UNEXPLAINED = "117"
# Unrealised gains: a posting here names its fund (ADR-0018).
UNREALISED = "133"
# Realised gains: a redemption's gain moves here from the fund's 133 (ADR-0018).
REALISED = "7632"

# One exchange account per currency: 135.<ISO 4217 code> (ADR-0021).
EXCHANGE_PREFIX = "135."

_BY_TYPE = {
    AccountType.CASH: "572",
    AccountType.WALLET: "570",
    AccountType.INVESTMENT: "250",
    AccountType.PENSION: "257",
    AccountType.PROPERTY: "211",
    AccountType.VEHICLE: "218",
    AccountType.OTHER_ASSET: "219",
    AccountType.LOAN: "170",
    AccountType.MORTGAGE: "170",
    AccountType.CREDIT_CARD: "520.TC",
    AccountType.OTHER_LIABILITY: "521",
    AccountType.PERSON: "552",
}


def system_account(code: str) -> SystemAccount | None:
    """The system account with this code, exchange accounts included; None if there's none."""
    if code.startswith(EXCHANGE_PREFIX) and code.removeprefix(EXCHANGE_PREFIX) in MINOR_UNITS:
        return SystemAccount(code, Kind.EQUITY)
    return _BY_CODE.get(code)


def system_account_of(account_type: AccountType) -> SystemAccount:
    """The system account a user's account sits under, worked out from its type (ADR-0016)."""
    return _BY_CODE[_BY_TYPE[account_type]]
