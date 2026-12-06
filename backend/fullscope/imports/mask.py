"""Mask IBANs, card and account numbers to their last four digits (ADR-0019, Privacy).

Errs on the side of privacy: a long reference number is masked too.
"""

import re

_SEP = r"[ -]?"
# Any country's IBAN: 2 letters, 2 check digits, then: the Spanish account grouping
# (4-4-2-10), 11-30 letters and digits in one run, or groups of four (letters only in the
# first, the bank code) with a shorter last group.
_IBAN = re.compile(
    rf"\b[A-Z]{{2}}\d{{2}}(?:{_SEP}\d{{4}}{_SEP}\d{{4}}{_SEP}\d{{2}}{_SEP}\d{{10}}"
    rf"|[A-Z0-9]{{11,30}}|{_SEP}[A-Z0-9]{{4}}(?:{_SEP}\d{{4}}){{1,6}}(?:{_SEP}\d{{1,3}})?)\b"
)
# A Spanish account number (CCC): 20 digits, plain, grouped 4-4-2-10 or in five groups of
# four. Five groups are masked whole even when they are a card and another number.
_ACCOUNT = re.compile(
    rf"(?<!\d)\d{{4}}(?:{_SEP}\d{{4}}{_SEP}\d{{2}}{_SEP}\d{{10}}|(?:{_SEP}\d{{4}}){{4}})(?!\d)"
)
# Any run of 13 or more digits.
_LONG = re.compile(r"(?<!\d)\d{13,}(?!\d)")
# A card number: 13-19 digits, single spaces or hyphens allowed between them.
_CARD = re.compile(rf"(?<!\d)\d(?:{_SEP}\d){{12,18}}(?!\d)")
# An IBAN-shaped match with fewer digits is ordinary text, such as a product code.
_MIN_IBAN_DIGITS = 8


def _masked(text: str) -> str:
    return "****" + re.sub(r"\D", "", text)[-4:]


def _valid_iban(text: str) -> bool:
    """ISO 13616 check digits: the rearranged number, letters as 10-35, mod 97 is 1."""
    compact = re.sub(r"[ -]", "", text)
    rearranged = compact[4:] + compact[:4]
    return int("".join(str(int(char, 36)) for char in rearranged)) % 97 == 1


def _iban(match: re.Match[str]) -> str:
    text = match.group()
    if len(re.sub(r"\D", "", text)) < _MIN_IBAN_DIGITS:
        return text
    # A grouped match can run into a number that follows, such as a year: keep the longest
    # valid IBAN and leave the rest. If none is valid, mask it all.
    ends = sorted({group.end() for group in re.finditer(r"[A-Z0-9]+", text)}, reverse=True)
    for end in ends:
        if _valid_iban(text[:end]):
            return _masked(text[:end]) + text[end:]
    return _masked(text)


def mask(text: str) -> str:
    text = _IBAN.sub(_iban, text)
    for pattern in (_ACCOUNT, _LONG, _CARD):
        text = pattern.sub(lambda match: _masked(match.group()), text)
    return text
