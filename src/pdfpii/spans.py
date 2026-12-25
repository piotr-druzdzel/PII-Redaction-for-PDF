"""What every detector returns: pieces of text with a kind of personal data."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import StrEnum


class Kind(StrEnum):
    """The kinds of personal data this project looks for."""

    PERSON = "PERSON"
    ADDRESS = "ADDRESS"
    EMAIL = "EMAIL"
    PHONE = "PHONE"
    BIRTH_DATE = "BIRTH_DATE"
    NATIONAL_ID = "NATIONAL_ID"
    TAX_ID = "TAX_ID"
    BANK_ACCOUNT = "BANK_ACCOUNT"
    CARD = "CARD"


@dataclass(frozen=True, order=True)
class Span:
    """The characters `start` to `end` (exclusive) of a text."""

    start: int
    end: int
    kind: Kind
    score: float = 1.0


def merge(spans: Iterable[Span]) -> list[Span]:
    """Join overlapping spans, so that every character belongs to at most one.

    Everything that any of the overlapping spans covers stays covered. The kind is the one with
    the highest score, and the longer span wins a tie.
    """
    merged: list[Span] = []
    best: list[tuple[float, int]] = []
    for span in sorted(spans):
        strength = (span.score, span.end - span.start)
        if merged and span.start < merged[-1].end:
            last = merged[-1]
            winner = span if strength > best[-1] else last
            merged[-1] = Span(last.start, max(last.end, span.end), winner.kind, winner.score)
            best[-1] = max(strength, best[-1])
        else:
            merged.append(span)
            best.append(strength)
    return merged


def repeat_pattern(value: str, kind: Kind) -> re.Pattern[str] | None:
    """A pattern for other occurrences of a value, or None if the value says too little.

    Line breaks, spaces and capitals may differ. With names more care is needed, because a word
    like `data` or `controller` may have been taken for a person. A full name counts in any
    spelling, a single name only with the same capitals, and a word without a capital not at all.
    """
    if len(re.sub(r"\W", "", value)) < 4:
        return None
    words = value.split()
    flags = re.IGNORECASE
    if kind is Kind.PERSON:
        capitals = [word[0].isupper() for word in words]
        if not any(capitals):
            return None
        if len(words) < 2 or not all(capitals):
            flags = re.NOFLAG
    return re.compile(r"(?<!\w)" + r"\s*".join(map(re.escape, words)) + r"(?!\w)", flags)


def with_repeats(text: str, spans: Iterable[Span]) -> list[Span]:
    """Add every other occurrence of a value that was found somewhere in the text.

    A name that a detector sees in the first paragraph must not survive in the footer.
    """
    found = list(spans)
    values = {" ".join(text[span.start : span.end].split()): span for span in reversed(found)}
    repeats = [
        replace(span, start=match.start(), end=match.end())
        for value, span in values.items()
        if (pattern := repeat_pattern(value, span.kind))
        for match in pattern.finditer(text)
    ]
    return merge(found + repeats)
