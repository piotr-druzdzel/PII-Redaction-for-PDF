"""The synthetic documents: exact positions, valid and look-alike numbers, reserved ranges."""

from __future__ import annotations

import re

import pytest

from pdfpii import checksums, metrics
from pdfpii.pdf import read_text
from pdfpii.redact import open_for_reading
from pdfpii.spans import Kind, Span
from pdfpii.synth.corpus import TEMPLATES, corpus
from pdfpii.synth.render import Document
from pdfpii.synth.world import NEUTRAL, TRAP


@pytest.fixture(scope="module")
def documents() -> list[Document]:
    return [*corpus("tuning", 2), *corpus("test", 2)]


def values(documents: list[Document], kind: Kind) -> list[str]:
    return [d.text[s.start : s.end] for d in documents for s in d.truth if s.kind is kind]


def test_the_corpus_is_reproducible() -> None:
    first, second = (next(iter(corpus("test", 1))) for _ in range(2))
    assert (first.text, first.items) == (second.text, second.items)


def test_the_two_parts_share_no_template() -> None:
    for language in ("en", "pl"):
        tuning, test = TEMPLATES["tuning", language], TEMPLATES["test", language]
        assert tuning.keys() == test.keys()
        assert set(tuning.values()).isdisjoint(test.values())


def test_the_positions_refer_to_the_text_of_the_file(documents: list[Document]) -> None:
    for document in documents:
        opened, layer = open_for_reading(document.pdf)
        assert layer.text == read_text(opened).text == document.text
        opened.close()


def test_every_kind_occurs_and_every_document_has_traps(documents: list[Document]) -> None:
    for language in ("en", "pl"):
        part = [d for d in documents if d.language == language]
        assert {s.kind for d in part for s in d.truth} == set(Kind)
    assert all(document.marked(TRAP) for document in documents)


def test_no_identifier_can_belong_to_anyone(documents: list[Document]) -> None:
    for pesel in values(documents, Kind.NATIONAL_ID):
        assert checksums.is_pesel(pesel)
        assert 61 <= int(pesel[2:4]) <= 72  # born between 2200 and 2299
    for nip in values(documents, Kind.TAX_ID):
        assert checksums.is_nip(re.sub(r"\D", "", nip))
        assert nip[1:3] == "00"
    for iban in values(documents, Kind.BANK_ACCOUNT):
        compact = re.sub(r"\s", "", iban)
        assert checksums.is_iban(compact)
        assert compact[4:8] in ("0000", "TEST")
    for email in values(documents, Kind.EMAIL):
        assert re.search(r"@\s?example\.\s?(com|org|net)$", email)
    for phone in values(documents, Kind.PHONE):
        digits = re.sub(r"\D", "", phone)
        assert re.match(r"(48)?99|(44|0)7700900|02079460|01134960", digits)
    assert all(checksums.is_card(re.sub(r"\D", "", c)) for c in values(documents, Kind.CARD))


def test_long_numbers_among_the_traps_fail_every_checksum(documents: list[Document]) -> None:
    for document in documents:
        for item in document.marked(TRAP):
            digits = re.sub(r"\s", "", document.text[item.start : item.end])
            if digits.isdecimal():
                assert not checksums.is_pesel(digits)
                assert not checksums.is_nip(digits)
                assert not checksums.is_card(digits)


def test_a_perfect_and_an_empty_result(documents: list[Document]) -> None:
    perfect = [metrics.score(d, d.truth) for d in documents]
    empty = [metrics.score(d, []) for d in documents]
    assert (metrics.leak_rate(perfect), metrics.over_redaction(perfect)) == (0, 0)
    assert (metrics.leak_rate(empty), metrics.over_redaction(empty)) == (1, 0)
    assert metrics.type_accuracy(perfect) == metrics.precision(perfect) == 1


def test_half_a_name_counts_as_a_leak(documents: list[Document]) -> None:
    document = documents[0]
    truth = next(s for s in document.truth if s.kind is Kind.PERSON)
    half = Span(truth.start, truth.end - 2, Kind.PERSON)
    others = [s for s in document.truth if s != truth]
    result = metrics.score(document, [half, *others])
    assert [i.leaked for i in result.items].count(True) == 1
    assert not any(item.missed for item in result.items)


def test_company_contacts_are_neutral_and_traps_are_not() -> None:
    document = next(d for d in corpus("test", 1) if d.marked(NEUTRAL))
    neutral, trap = document.marked(NEUTRAL)[0], document.marked(TRAP)[0]
    kept = metrics.score(document, [Span(neutral.start, neutral.end, Kind.ADDRESS)])
    assert (kept.ordinary_hidden, kept.found_wrong) == (0, 0)
    hit = metrics.score(document, [Span(trap.start, trap.end, Kind.PERSON)])
    assert (hit.traps_hit, hit.found_wrong) == (1, 1)
    assert hit.ordinary_hidden > 0


def test_the_bootstrap_keeps_templates_together(documents: list[Document]) -> None:
    results = [metrics.score(d, []) for d in documents]
    samples = metrics.resample(results, 50)
    assert samples.shape == (50, len(results))
    low, high = metrics.interval(metrics.leak_samples(results, samples))
    assert low == high == 1
