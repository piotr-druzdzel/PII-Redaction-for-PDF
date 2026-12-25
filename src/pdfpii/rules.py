"""Regular expressions with checksums: exact for structured identifiers, blind for names.

The patterns accept a line break wherever a value may be wrapped, because PDF text is broken into
lines. Names and addresses have no fixed form, so there is no rule for them.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

from pdfpii import checksums
from pdfpii.spans import Kind, Span, merge

# The top-level domain may be on the next line, but only a known one: after a full stop at the end
# of a sentence, any word could follow.
EMAIL = re.compile(
    r"[\w.+'-]+\s?@\s?(?:[a-z0-9-]+\.)+(?:[a-z]{2,}|\n(?:com|org|net|info|eu|pl|uk|de))(?![\w@])",
    re.IGNORECASE,
)
DIGIT_GROUPS = re.compile(r"(?<![\w/])\d(?:[ \n-]?\d){8,33}(?![\w/])")
IBAN = re.compile(r"(?<!\w)[A-Z]{2}\d{2}(?:[ \n]?[A-Z0-9]){11,30}(?!\w)")
PHONE = re.compile(
    r"""(?<![\w/.,-])(?<!\d[ ])(?:
        \+48(?:[ \n-]{0,2}\d){9}                                  # +48 99 123 45 67
      | \+44[ ]?(?:\(0\))?(?:[ \n-]{0,2}\d){10}                    # +44 7700 900123
      | \+(?!44|48)\d{1,3}[ -]?\(?\d(?:[ ()-]{0,2}\d){6,11}        # any other country
      | \(0?\d{2,4}\)[ \n]?\d{3,4}[ \n-]?\d{3,4}                   # (0113) 496 0123
      | 0\d{4}[ \n]\d{6}                                           # 07700 900123
      | 0\d{2}[ \n]\d{4}[ \n]\d{4}                                 # 020 7946 0123
      | 0\d{3}[ \n]\d{3}[ \n]\d{4}                                 # 0113 496 0123
      | \d{3}[ \n-]\d{3}[ \n-]\d{3}                                # 501 234 567
      | \d{2}[ \n]\d{3}[ \n]\d{2}[ \n]\d{2}                        # 22 123 45 67
    )(?![\w/-]|[.,]\d|[ ]\d)""",
    re.VERBOSE,
)
PHONE_WORD = re.compile(
    r"(?:tel|telefon\w*|phone|mob|mobile|kom|fax|faks)\b[.:]?\s*$", re.IGNORECASE
)
BARE_NUMBER = re.compile(r"(?<!\w)\d{9,11}(?!\w)")
MONTHS = (
    "stycznia|lutego|marca|kwietnia|maja|czerwca|lipca|sierpnia|września|października|listopada|"
    "grudnia|january|february|march|april|may|june|july|august|september|october|november|december"
)
DATE = re.compile(
    rf"(?<!\w)(?:\d{{1,2}}[./ -]\d{{1,2}}[./ -]\d{{4}}|\d{{4}}-\d{{2}}-\d{{2}}"
    rf"|\d{{1,2}}\s(?:{MONTHS})\s\d{{4}})(?!\w)",
    re.IGNORECASE,
)
BIRTH_WORD = re.compile(
    r"(?:\bur\.|urodz\w*(?:\(a\))?|\bborn(?:\s+on)?|birth|\bDOB)[\s:]*$", re.IGNORECASE
)


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value)


def _numbers(text: str) -> Iterator[Span]:
    """Numbers whose checksum gives them away."""
    for match in IBAN.finditer(text):
        # The pattern may run into the next word, so shorten it until the checksum is right.
        for end in range(match.end(), match.start() + 14, -1):
            value = re.sub(r"\s", "", text[match.start() : end])
            if checksums.is_iban(value) and not text[end - 1].isspace():
                yield Span(match.start(), end, Kind.BANK_ACCOUNT)
                break
    for match in DIGIT_GROUPS.finditer(text):
        digits = _digits(match[0])
        if checksums.is_pesel(digits):
            yield Span(*match.span(), Kind.NATIONAL_ID)
        elif checksums.is_nip(digits):
            yield Span(*match.span(), Kind.TAX_ID)
        elif checksums.is_card(digits):
            yield Span(*match.span(), Kind.CARD)
        elif checksums.is_iban("PL" + digits):
            yield Span(*match.span(), Kind.BANK_ACCOUNT)


def _phones(text: str) -> Iterator[Span]:
    for match in PHONE.finditer(text):
        yield Span(*match.span(), Kind.PHONE)
    for match in BARE_NUMBER.finditer(text):
        if PHONE_WORD.search(text, max(0, match.start() - 12), match.start()):
            yield Span(*match.span(), Kind.PHONE)


def _birth_dates(text: str) -> Iterator[Span]:
    for match in DATE.finditer(text):
        if BIRTH_WORD.search(text, max(0, match.start() - 20), match.start()):
            yield Span(*match.span(), Kind.BIRTH_DATE)


def find(text: str) -> list[Span]:
    """Every structured identifier in the text."""
    numbers = list(_numbers(text))
    taken = {position for span in numbers for position in range(span.start, span.end)}
    others = [Span(*match.span(), Kind.EMAIL) for match in EMAIL.finditer(text)]
    others += [
        span
        for span in (*_phones(text), *_birth_dates(text))
        if taken.isdisjoint(range(span.start, span.end))
    ]
    return merge(numbers + others)
