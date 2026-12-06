"""Mask IBANs, card and account numbers to their last four digits (ADR-0019, Privacy).

Errs on the side of privacy: a long reference number is masked too.
"""

import re

_SEP = r"[ -]?"
# Any country's IBAN: 2 letters, 2 digits, then: the Spanish account grouping (4-4-2-10),
# 11-30 letters and digits in one run, or groups of four (letters only in the first, the
# bank code, so a following word is never swallowed) with a shorter last group.
_IBAN = re.compile(
    rf"\b[A-Z]{{2}}\d{{2}}(?:{_SEP}\d{{4}}{_SEP}\d{{4}}{_SEP}\d{{2}}{_SEP}\d{{10}}"
    rf"|[A-Z0-9]{{11,30}}|{_SEP}[A-Z0-9]{{4}}(?:{_SEP}\d{{4}}){{1,6}}(?:{_SEP}\d{{1,3}})?)\b"
)
# 13 or more digits, single spaces or hyphens allowed between them: card numbers in any
# grouping, and Spanish account numbers (4-4-2-10).
_DIGITS = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,}(?!\d)")
# An IBAN-shaped match with fewer digits is ordinary text, such as a product code.
_MIN_IBAN_DIGITS = 8


def _last_four(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group())
    if len(digits) < _MIN_IBAN_DIGITS:
        return match.group()
    return "****" + digits[-4:]


def mask(text: str) -> str:
    for pattern in (_IBAN, _DIGITS):
        text = pattern.sub(_last_four, text)
    return text
