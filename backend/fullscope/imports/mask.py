"""Mask IBANs and card numbers to their last four digits (ADR-0019, Privacy)."""

import re

# Spanish IBAN: ES + 22 digits, plain or in groups of four.
_IBAN = re.compile(r"\bES\d{2}(?: ?\d{4}){5}\b")
# A card number in four groups of four.
_GROUPED_CARD = re.compile(r"(?<!\d)\d{4}(?:[ -]\d{4}){3}(?!\d)")
# Card numbers (13-19 digits) and any longer run of digits, such as an account number.
_DIGITS = re.compile(r"(?<!\d)\d{13,}(?!\d)")


def _last_four(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group())
    return "****" + digits[-4:]


def mask(text: str) -> str:
    for pattern in (_IBAN, _GROUPED_CARD, _DIGITS):
        text = pattern.sub(_last_four, text)
    return text
