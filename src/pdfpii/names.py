"""The same person under several forms: `Jan Kowalski`, `Janowi Kowalskiemu`, `J. Kowalski`."""

from __future__ import annotations

import re
from collections.abc import Iterable

from pdfpii.spans import Kind, Span

WORD = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*")
INITIAL = re.compile(r"(?<!\w)[^\W\d_]\.\s?$")
# Case endings of Polish names, longest first. The endings ą and ę count as the same letter.
ENDINGS = (
    "iego", "iemu", "owi", "iej", "ego", "emu", "iem", "em", "im", "ym", "ej", "ie", "ii", "ię",
    "ia", "ę", "a", "u", "y", "i", "e", "o",
)  # fmt: skip
# Endings change the last consonant of the stem: Dorota, Dorocie; Agnieszka, Agnieszce.
SOFTENED = (("rz", "r"), ("dz", "d"), ("ń", "n"), ("ł", "l"), ("k", "c"), ("t", "c"))


def stem(name: str, language: str) -> str:
    """A key that all case forms of a Polish name share; other languages only drop the case."""
    word = name.casefold().replace("’", "'").removesuffix("'s")
    if language != "pl":
        return word
    word = word.replace("ó", "o").replace("ą", "ę")
    for ending in ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= 2:
            word = word.removesuffix(ending)
            break
    word = word.removesuffix("i") if len(word) > 3 else word
    for soft, hard in SOFTENED:
        if word.endswith(soft):
            word = word.removesuffix(soft) + hard
            break
    # The vowel that disappears: Marek, Marka; Kozioł, Kozła; Stępień, Stępnia.
    return re.sub(r"(?<=\w\w)i?[eo](?=[clnr]$)", "", word)


def parts(name: str) -> list[str]:
    """The words of a name without initials."""
    return [word for word in WORD.findall(name) if len(word) > 2]


def other_mentions(text: str, spans: Iterable[Span], language: str) -> list[Span]:
    """Every word of a found name, wherever else it occurs.

    Detectors are good at `Jan Kowalski` and bad at `Dear Jan` or at a lone surname. Only full
    names spread, and only to words with a capital letter: a single word may be a false alarm.
    """
    known = {
        stem(word, language)
        for span in spans
        if span.kind is Kind.PERSON
        for words in [parts(text[span.start : span.end])]
        if len(words) > 1
        for word in words
    }
    found = []
    for match in WORD.finditer(text):
        if match[0][0].isupper() and stem(match[0], language) in known:
            before = INITIAL.search(text, max(0, match.start() - 4), match.start())
            start = before.start() if before else match.start()
            found.append(Span(start, match.end(), Kind.PERSON))
    return found


def same_person(first: str, second: str, language: str) -> bool:
    """Whether the shorter name can stand for the longer one, initials included."""
    short, long = sorted((WORD.findall(first), WORD.findall(second)), key=len)
    left = [word.casefold() for word in long]
    for word in short:
        for candidate in left:
            initial = len(word) == 1 or len(candidate) == 1
            if stem(word, language) == stem(candidate, language) or (
                initial and word[0].casefold() == candidate[0]
            ):
                left.remove(candidate)
                break
        else:
            return False
    return any(len(word) > 1 for word in short)
