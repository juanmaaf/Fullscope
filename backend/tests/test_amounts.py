import pytest

from fullscope.balances.core import MAX_MINOR, InvalidAmount, format_amount, parse_amount

EUR, JPY, KWD = 2, 0, 3


@pytest.mark.parametrize(
    ("text", "minor_units", "minor", "shown"),
    [
        ("1234.56", EUR, 123456, "1234.56"),
        ("1234.5", EUR, 123450, "1234.50"),
        ("0", EUR, 0, "0.00"),
        ("-50", EUR, -5000, "-50.00"),
        ("-0.05", EUR, -5, "-0.05"),
        ("-0", EUR, 0, "0.00"),
        ("1234", JPY, 1234, "1234"),
        ("1.235", KWD, 1235, "1.235"),
    ],
)
def test_amounts_round_trip_exactly(text: str, minor_units: int, minor: int, shown: str) -> None:
    assert parse_amount(text, minor_units) == minor
    assert format_amount(minor, minor_units) == shown


@pytest.mark.parametrize(("text", "minor_units"), [("1234.5", JPY), ("1.234", EUR)])
def test_too_many_decimals_is_rejected_not_rounded(text: str, minor_units: int) -> None:
    with pytest.raises(InvalidAmount):
        parse_amount(text, minor_units)


@pytest.mark.parametrize(
    "text",
    ["", "abc", "1,234.56", "1e3", "12.", ".5", "+5", " 5", "5 ", "--5", "١٢٣", "NaN", "Infinity"],
)
def test_malformed_amount_is_rejected(text: str) -> None:
    with pytest.raises(InvalidAmount):
        parse_amount(text, EUR)


def test_limit_is_inclusive() -> None:
    assert parse_amount("10000000000000", EUR) == MAX_MINOR
    assert parse_amount("-10000000000000", EUR) == -MAX_MINOR
    with pytest.raises(InvalidAmount):
        parse_amount("10000000000000.01", EUR)
    with pytest.raises(InvalidAmount):
        parse_amount("9" * 100, EUR)
    with pytest.raises(InvalidAmount):
        parse_amount("9" * 5000, EUR)  # beyond int()'s digit limit
