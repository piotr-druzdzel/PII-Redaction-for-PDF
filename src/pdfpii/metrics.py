"""How much personal data survives, and how much ordinary text is lost."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from pdfpii.spans import Kind, Span
from pdfpii.synth.render import Document
from pdfpii.synth.world import TRAP

# Leaving the abbreviation of "street" in place tells nobody anything.
ABBREVIATION = re.compile(r"\b(?:ul|al|pl|os)\.", re.IGNORECASE)

# Some tools only say "account number" or "government id", so the type is judged by group.
GROUP: dict[Kind, str] = {
    kind: "NUMBER"
    if kind in (Kind.NATIONAL_ID, Kind.TAX_ID, Kind.BANK_ACCOUNT, Kind.CARD)
    else kind.value
    for kind in Kind
}


@dataclass(frozen=True)
class ItemResult:
    """What happened to one item of personal data."""

    kind: Kind
    characters: int
    left: int
    right_type: bool

    @property
    def leaked(self) -> bool:
        """An item leaks if a single letter or digit of it stays readable."""
        return self.left > 0

    @property
    def missed(self) -> bool:
        """Nothing of the item was hidden."""
        return self.left == self.characters


@dataclass(frozen=True)
class DocumentResult:
    """The score of one detector on one document. Only letters and digits count."""

    language: str
    template: str
    items: tuple[ItemResult, ...]
    ordinary: int
    ordinary_hidden: int
    traps: int
    traps_hit: int
    found: int = 0
    found_wrong: int = 0


def _solid(text: str, start: int, end: int) -> list[int]:
    skip = {
        start + position
        for match in ABBREVIATION.finditer(text[start:end])
        for position in range(*match.span())
    }
    return [i for i in range(start, end) if text[i].isalnum() and i not in skip]


def score(document: Document, spans: Sequence[Span]) -> DocumentResult:
    text = document.text
    hidden: dict[int, Kind] = {i: s.kind for s in spans for i in range(s.start, s.end)}
    items = []
    for truth in document.truth:
        solid = _solid(text, truth.start, truth.end)
        kinds = [GROUP[hidden[i]] for i in solid if i in hidden]
        right = kinds.count(GROUP[truth.kind]) * 2 > len(kinds)
        items.append(ItemResult(truth.kind, len(solid), len(solid) - len(kinds), right))
    neutral = {
        i for item in document.items if item.label != TRAP for i in range(item.start, item.end)
    }
    ordinary = [i for i, c in enumerate(text) if c.isalnum() and i not in neutral]
    traps = document.marked(TRAP)
    return DocumentResult(
        language=document.language,
        template=document.template,
        items=tuple(items),
        ordinary=len(ordinary),
        ordinary_hidden=sum(i in hidden for i in ordinary),
        traps=len(traps),
        traps_hit=sum(any(i in hidden for i in range(t.start, t.end)) for t in traps),
        found=len(spans),
        found_wrong=sum(neutral.isdisjoint(range(s.start, s.end)) for s in spans),
    )


def leak_rate(results: Iterable[DocumentResult], kind: Kind | None = None) -> float:
    """The share of items with anything left to read."""
    items = [i for r in results for i in r.items if kind is None or i.kind == kind]
    return sum(i.leaked for i in items) / len(items) if items else float("nan")


def missed_rate(results: Iterable[DocumentResult]) -> float:
    items = [i for r in results for i in r.items]
    return sum(i.missed for i in items) / len(items)


def character_leak_rate(results: Iterable[DocumentResult]) -> float:
    items = [i for r in results for i in r.items]
    return sum(i.left for i in items) / sum(i.characters for i in items)


def over_redaction(results: Iterable[DocumentResult]) -> float:
    """The share of ordinary letters and digits that were hidden."""
    results = list(results)
    return sum(r.ordinary_hidden for r in results) / sum(r.ordinary for r in results)


def trap_rate(results: Iterable[DocumentResult]) -> float:
    results = list(results)
    return sum(r.traps_hit for r in results) / sum(r.traps for r in results)


def precision(results: Iterable[DocumentResult]) -> float:
    """The share of findings that touch personal data (or the contact data of a company)."""
    results = list(results)
    found = sum(r.found for r in results)
    return 1 - sum(r.found_wrong for r in results) / found if found else float("nan")


def type_accuracy(results: Iterable[DocumentResult]) -> float:
    """The share of the items that were hidden, at least in part, under the right type."""
    items = [i for r in results for i in r.items if not i.missed]
    return sum(i.right_type for i in items) / len(items) if items else float("nan")


def resample(results: Sequence[DocumentResult], times: int, seed: int = 0) -> NDArray[np.int64]:
    """Bootstrap samples as rows of document numbers.

    Documents of one template resemble each other, so the templates are drawn first and then the
    documents within each of them. Every language keeps its share.
    """
    rng = np.random.default_rng(seed)
    groups: dict[str, dict[str, list[int]]] = {}
    for number, result in enumerate(results):
        groups.setdefault(result.language, {}).setdefault(result.template, []).append(number)
    rows = []
    for _ in range(times):
        row: list[int] = []
        for templates in groups.values():
            members = list(templates.values())
            for choice in rng.integers(len(members), size=len(members)):
                row.extend(rng.choice(members[choice], size=len(members[choice])))
        rows.append(row)
    return np.array(rows)


def leak_samples(
    results: Sequence[DocumentResult],
    samples: NDArray[np.int64],
    kind: Kind | None = None,
) -> NDArray[np.float64]:
    """The leak rate of every bootstrap sample."""
    items = [[i for i in r.items if kind is None or i.kind == kind] for r in results]
    leaked = np.array([sum(i.leaked for i in row) for row in items])
    total = np.array([len(row) for row in items])
    return _ratio(leaked, total, samples)


def over_redaction_samples(
    results: Sequence[DocumentResult], samples: NDArray[np.int64]
) -> NDArray[np.float64]:
    hidden = np.array([r.ordinary_hidden for r in results])
    return _ratio(hidden, np.array([r.ordinary for r in results]), samples)


def _ratio(
    part: NDArray[np.int64], whole: NDArray[np.int64], samples: NDArray[np.int64]
) -> NDArray[np.float64]:
    ratio: NDArray[np.float64] = part[samples].sum(axis=1) / whole[samples].sum(axis=1)
    return ratio


def interval(values: NDArray[np.float64]) -> tuple[float, float]:
    """The middle 95% of the bootstrap samples."""
    low, high = np.nanpercentile(values, [2.5, 97.5])
    return float(low), float(high)
