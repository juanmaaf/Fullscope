"""Exchange rate text: validated, never rounded. #10 reads it with Decimal."""

import re

MAX_LENGTH = 40
# [0-9], not \d: \d also matches other scripts' digits.
_RATE = re.compile(r"[0-9]+(\.[0-9]+)?")


class InvalidRate(ValueError):
    pass


def check_rate(text: str) -> str:
    """Return the rate text unchanged if it is a positive plain decimal."""
    if len(text) > MAX_LENGTH or not _RATE.fullmatch(text):
        raise InvalidRate("Enter a rate like 1.0835 (a dot for decimals).")
    if text.strip("0.") == "":
        raise InvalidRate("A rate must be more than 0.")
    return text
