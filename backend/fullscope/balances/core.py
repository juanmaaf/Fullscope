"""Amounts as text <-> integer minor units (ADR-0004).

Integer arithmetic on the digits only: nothing is ever rounded, and no float is involved.
Input with more decimals than the currency has is rejected.
"""

import re

# 10^15 minor units: far below SQLite's 64-bit integers, so sums can't overflow.
MAX_MINOR = 10**15
# Longer text is always over MAX_MINOR; checked first, as int() refuses > 4300 digits.
MAX_LENGTH = 40
# [0-9], not \d: \d also matches other scripts' digits, which int() would accept.
_AMOUNT = re.compile(r"-?[0-9]+(\.[0-9]+)?")


class InvalidAmount(ValueError):
    pass


def parse_amount(text: str, minor_units: int) -> int:
    """'1234.5' with 2 minor units -> 123450."""
    if len(text) > MAX_LENGTH:
        raise InvalidAmount("Amount too large.")
    if not _AMOUNT.fullmatch(text):
        raise InvalidAmount("Enter an amount like 1234.56 (a dot for decimals, no separators).")
    decimals = len(text.partition(".")[2])
    if decimals > minor_units:
        raise InvalidAmount(f"This currency has {minor_units} decimals at most.")
    minor = int(text.replace(".", "")) * 10 ** (minor_units - decimals)
    if abs(minor) > MAX_MINOR:
        raise InvalidAmount("Amount too large.")
    return minor


def format_amount(minor: int, minor_units: int) -> str:
    """123450 with 2 minor units -> '1234.50'."""
    sign = "-" if minor < 0 else ""
    whole, fraction = divmod(abs(minor), 10**minor_units)
    return f"{sign}{whole}.{fraction:0{minor_units}d}" if minor_units else f"{sign}{whole}"
