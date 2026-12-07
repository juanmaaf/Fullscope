"""Budget bars (#181, ADR-0023), pure: limits in force, spent, over and pace. Exact amounts."""

from collections.abc import Callable
from datetime import date

from fullscope.budgets.core import Bar, Limit, Target, bars, in_force, pace
from fullscope.journal.chart import Kind
from fullscope.networth.core import Rates
from fullscope.statement.core import Item, statement

FOOD, BAR = 1, 2  # categories under 602 Supplies
SUPPLIES = Target(line="602")
GROCERIES = Target(category_id=FOOD)
CASH = Target(line="629.EF")


def limit(target: Target, month: str, amount: int | None) -> Limit:
    return Limit(target, date.fromisoformat(f"{month}-01"), amount)


def spend(on: str, minor: int, category: int | None = FOOD, currency: str = "EUR") -> Item:
    return Item(
        line="602" if category else "629.EF",
        kind=Kind.EXPENSE,
        date=date.fromisoformat(on),
        currency=currency,
        minor=minor,
        entry_id=None,
        note=None,
        account_id=1,
        category_id=category,
    )


def march(
    *items: Item, rates: Rates | None = None, today: str = "2026-04-15"
) -> Callable[..., list[Bar]]:
    """March's bars for the limits given, with these postings."""
    start, end = date(2026, 3, 1), date(2026, 3, 31)
    result = statement(start, end, "EUR", list(items), rates or {})
    return lambda *limits: bars(list(limits), start, result, date.fromisoformat(today))


# 1 and 2. The limit in force
def test_a_limit_holds_until_changed_or_removed() -> None:
    limits = [
        limit(GROCERIES, "2026-03", 10000),
        limit(GROCERIES, "2026-06", 15000),
        limit(GROCERIES, "2026-08", None),
    ]

    def amount(month: str) -> int | None:
        found = in_force(limits, date.fromisoformat(f"{month}-01"))
        return found[0].amount_minor if found else None

    assert [amount(m) for m in ("2026-02", "2026-03", "2026-04", "2026-05")] == [
        None,
        10000,
        10000,
        10000,
    ]
    assert [amount(m) for m in ("2026-06", "2026-07", "2026-08", "2027-01")] == [
        15000,
        15000,
        None,
        None,
    ]


# 3. A parent's spent is its line
def test_a_parents_spent_is_its_line() -> None:
    [bar] = march(spend("2026-03-02", 3000, FOOD), spend("2026-03-03", 1250, BAR))(
        limit(SUPPLIES, "2026-01", 10000)
    )
    assert (bar.spent_minor, len(bar.rows)) == (4250, 2)


# 4. A category's spent is its own rows, net of refunds
def test_a_categorys_spent_is_its_own_rows_net_of_refunds() -> None:
    result = march(
        spend("2026-03-02", 3000, BAR), spend("2026-03-03", 1250), spend("2026-03-09", -500)
    )
    [bar] = result(limit(GROCERIES, "2026-03", 10000))
    assert bar.spent_minor == 750


# 5. Cash spending
def test_cash_spendings_bar_is_the_629_ef_line() -> None:
    [bar] = march(spend("2026-03-31", 4000, None), spend("2026-03-02", 3000))(
        limit(CASH, "2026-03", 5000)
    )
    assert bar.spent_minor == 4000


# 6. Other currencies at their own date's rate, rounded once
def test_a_foreign_posting_counts_at_its_own_dates_rate() -> None:
    rates: Rates = {"USD": [(date(2026, 3, 1), "0.9"), (date(2026, 3, 10), "0.95")]}
    usd = [spend("2026-03-05", 1005, currency="USD"), spend("2026-03-12", 1005, currency="USD")]
    [bar] = march(*usd, rates=rates)(limit(GROCERIES, "2026-03", 10000))
    assert bar.spent_minor == 905 + 955  # 9.045 -> 9.05 and 9.5475 -> 9.55


# 7. A month without spending
def test_a_month_with_no_postings_still_shows_the_bar() -> None:
    [bar] = march()(limit(GROCERIES, "2026-03", 10000))
    assert (bar.spent_minor, bar.over_minor, bar.rows) == (0, 0, [])


# 8. Over the limit
def test_spent_past_the_limit_is_over_by_the_difference() -> None:
    [bar] = march(spend("2026-03-02", 12000))(limit(GROCERIES, "2026-03", 10000))
    assert (bar.over_minor, bar.left_minor) == (2000, 0)


def test_within_the_limit_the_rest_is_left() -> None:
    [bar] = march(spend("2026-03-02", 4250))(limit(GROCERIES, "2026-03", 10000))
    assert (bar.over_minor, bar.left_minor) == (0, 5750)


# 9. Pace
def test_pace_is_the_days_share_rounded_half_away_from_zero() -> None:
    assert pace(10000, date(2026, 4, 1), date(2026, 4, 15)) == 5000  # 15 of 30
    assert pace(10000, date(2026, 3, 1), date(2026, 3, 10)) == 3226  # 10 of 31: 32.258
    assert pace(10000, date(2026, 3, 1), date(2026, 3, 31)) == 10000
    assert pace(101, date(2026, 4, 1), date(2026, 4, 15)) == 51  # 50.5: half away from zero
    assert pace(10000, date(2026, 3, 1), date(2026, 4, 1)) is None  # a past month
    assert pace(10000, date(2026, 3, 1), date(2025, 3, 10)) is None  # same month, other year


def test_the_current_months_bar_has_a_pace() -> None:
    [bar] = march(today="2026-03-10")(limit(GROCERIES, "2026-03", 10000))
    assert bar.pace_minor == 3226


# 10. Month boundaries
def test_the_last_day_counts_and_the_next_months_first_does_not() -> None:
    [bar] = march(spend("2026-03-31", 100), spend("2026-04-01", 200), spend("2026-02-28", 400))(
        limit(GROCERIES, "2026-03", 10000)
    )
    assert bar.spent_minor == 100
