"""Fund math (#203, ADR-0018), pure: cost removed by a redemption, and a fund's position.

Amounts in minor units: 100_000 is 1,000.00 EUR (or 100000 JPY where said). Invented figures.
"""

from datetime import date

import pytest

from fullscope.funds.core import NeedsValue, Position, cost_removed, position


def d(text: str) -> date:
    return date.fromisoformat(f"2026-{text}")


# cost_removed(cost, book value, amount): rounded once, half away from zero (ADR-0020)


def test_proportional_cost():
    assert cost_removed(100_000, 120_000, 30_000) == 25_000  # gain 50.00


def test_rounds_once_to_the_minor_unit():
    assert cost_removed(100_000, 300_000, 10_000) == 3_333  # 33.333… -> 33.33, gain 66.67


def test_half_rounds_away_from_zero():
    assert cost_removed(100, 200, 1) == 1  # 0.005 -> 0.01, gain 0.00


def test_loss():
    assert cost_removed(100_000, 80_000, 40_000) == 50_000  # gain -100.00


def test_capped_at_the_cost():
    assert cost_removed(100_000, 90_000, 95_000) == 100_000  # 1,055.56 capped, gain -50.00


def test_whole_holding_removes_all_the_cost():
    assert cost_removed(100_000, 118_000, 120_317, whole=True) == 100_000  # gain 203.17


def test_no_cost_removes_nothing():
    assert cost_removed(0, 120_000, 30_000) == 0  # the whole amount is gain


@pytest.mark.parametrize("book", [0, -5_000])
def test_no_book_value_is_refused(book: int):
    with pytest.raises(NeedsValue, match="record the fund's value first"):
        cost_removed(100_000, book, 30_000)


def test_whole_holding_needs_no_book_value():
    assert cost_removed(100_000, 0, 30_000, whole=True) == 100_000


def test_currency_without_decimals():
    assert cost_removed(1_000, 3_000, 100) == 33  # JPY: 33.33 -> 33, gain 67


def test_amount_must_be_positive():
    with pytest.raises(ValueError, match="positive"):
        cost_removed(100_000, 120_000, 0)


# position(values, postings, unrealised, on): value, cost and gain at the end of `on`


def test_empty_history_has_no_position():
    assert position([], [], [], d("03-31")) is None


def test_buy_without_a_value():
    assert position([], [(d("03-01"), 100_000)], [], d("03-31")) == Position(
        100_000, 100_000, 0
    )


def test_buy_then_a_value():
    values = [(d("03-31"), 105_000)]
    assert position(values, [(d("03-01"), 100_000)], [], d("03-31")) == Position(
        105_000, 100_000, 5_000
    )


def test_value_on_the_buy_day_is_end_of_day():
    values = [(d("03-01"), 100_000)]
    assert position(values, [(d("03-01"), 100_000)], [], d("03-01")) == Position(
        100_000, 100_000, 0
    )


def test_values_only_have_no_gain():
    values = [(d("01-31"), 90_000), (d("02-28"), 95_000)]
    assert position(values, [], [], d("02-28")) == Position(95_000, 95_000, 0)


def test_gain_from_the_first_entry_on():
    values = [(d("01-31"), 90_000), (d("02-28"), 103_000)]
    assert position(values, [(d("02-10"), 10_000)], [], d("02-28")) == Position(
        103_000, 100_000, 3_000
    )


def test_between_two_values_a_later_value_does_not_count():
    values = [(d("03-31"), 105_000), (d("04-30"), 130_000)]
    postings = [(d("03-01"), 100_000), (d("04-10"), 20_000)]
    assert position(values, postings, [], d("04-15")) == Position(125_000, 120_000, 5_000)


def test_unrealised_postings_move_gain_out():
    """After a redemption of 300.00 from cost 1,000.00 and value 1,200.00 (gain 50.00 to 7632)."""
    values = [(d("05-31"), 120_000)]
    postings = [(d("05-01"), 100_000), (d("06-15"), -30_000)]
    unrealised = [(d("06-15"), 5_000)]
    assert position(values, postings, unrealised, d("06-15")) == Position(90_000, 75_000, 15_000)
    assert position(values, postings, unrealised, d("06-14")) == Position(
        120_000, 100_000, 20_000
    )
