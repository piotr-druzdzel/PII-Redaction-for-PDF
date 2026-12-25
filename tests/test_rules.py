"""Checksums, patterns, repeated values and Polish name forms."""

from __future__ import annotations

import pytest

from pdfpii import checksums, rules
from pdfpii.detectors import Rules, chunks, join_tokens, kind_of_number
from pdfpii.names import other_mentions, same_person, stem
from pdfpii.spans import Kind, Span, merge, with_repeats

# Examples from public documentation, not numbers of real people.
PESEL, NIP, IBAN, CARD = "44051401359", "1234563218", "GB82WEST12345698765432", "4111111111111111"


@pytest.mark.parametrize(
    ("check", "value"),
    [
        (checksums.is_pesel, PESEL),
        (checksums.is_nip, NIP),
        (checksums.is_iban, IBAN),
        (checksums.is_card, CARD),
    ],
)
def test_a_single_wrong_digit_breaks_the_checksum(check: object, value: str) -> None:
    assert callable(check)
    assert check(value)
    last = str((int(value[-1]) + 1) % 10)
    assert not check(value[:-1] + last)
    assert not check(value[:-1])


def test_a_pesel_number_needs_a_real_date() -> None:
    first_ten = "9913450000"
    assert not checksums.is_pesel(first_ten + str(checksums.pesel_check_digit(first_ten)))


@pytest.mark.parametrize(
    ("text", "kind", "value"),
    [
        ("PESEL 44051401359.", Kind.NATIONAL_ID, "44051401359"),
        ("NIP 123-456-32-18", Kind.TAX_ID, "123-456-32-18"),
        (
            "to GB82 WEST 1234 5698\n7654 32 today",
            Kind.BANK_ACCOUNT,
            "GB82 WEST 1234 5698\n7654 32",
        ),
        ("card 4111 1111 1111 1111,", Kind.CARD, "4111 1111 1111 1111"),
        ("mail anna.nowak@example.\norg now", Kind.EMAIL, "anna.nowak@example.\norg"),
        ("to anna.nowak@example.org.\nResults follow", Kind.EMAIL, "anna.nowak@example.org"),
        ("call +44 7700 900123\n2 May 2024", Kind.PHONE, "+44 7700 900123"),
        ("call +49 30 23125 000", Kind.PHONE, "+49 30 23125 000"),
        ("call 07700 900123.", Kind.PHONE, "07700 900123"),
        ("tel. +48 99 123 45\n67", Kind.PHONE, "+48 99 123 45\n67"),
        ("born on 2 May 1980,", Kind.BIRTH_DATE, "2 May 1980"),
        ("ur. 02.05.1980 r.", Kind.BIRTH_DATE, "02.05.1980"),
    ],
)
def test_structured_values_are_found(text: str, kind: Kind, value: str) -> None:
    found = rules.find(text)
    assert [(s.kind, text[s.start : s.end]) for s in found] == [(kind, value)]


@pytest.mark.parametrize(
    "text",
    [
        "order 44051401358",  # one digit away from a PESEL number
        "customer 1234563219",
        "parcel 4111 1111 1111 1112",
        "contract KT/4111/111111",
        "on 2 May 2024 and 02.05.2024",
        "a total of 6 050,58 and £1,373.77",
    ],
)
def test_look_alikes_are_left_alone(text: str) -> None:
    assert Rules().find(text, "en") == []


def test_merging_keeps_everything_covered() -> None:
    spans = [Span(0, 5, Kind.PERSON, 0.4), Span(3, 9, Kind.EMAIL, 0.9), Span(9, 12, Kind.PHONE)]
    assert merge(spans) == [Span(0, 9, Kind.EMAIL, 0.9), Span(9, 12, Kind.PHONE)]


def test_a_found_value_is_found_again_across_line_breaks() -> None:
    text = "Anna Nowak signed. ANNA\nNOWAK. Annabel Nowakowska."
    found = with_repeats(text, [Span(0, 10, Kind.PERSON)])
    assert [text[s.start : s.end] for s in found] == ["Anna Nowak", "ANNA\nNOWAK"]


@pytest.mark.parametrize(
    ("value", "others"),
    [
        ("Ewa Nowak", ["Ewa Nowak", "ewa nowak"]),
        ("Nowak", ["Nowak", "Nowak"]),
        ("controller", []),  # A false alarm must not spread.
    ],
)
def test_names_spread_only_with_their_capitals(value: str, others: list[str]) -> None:
    text = f"{value}: Ewa Nowak, ewa nowak, Nowak, the controller."
    found = with_repeats(text, [Span(0, len(value), Kind.PERSON)])
    assert [text[s.start : s.end] for s in found if s.start] == others


@pytest.mark.parametrize(
    "forms",
    [
        # None of these names is used by the document generator.
        "Rafał Rafała Rafałowi Rafałem Rafale",
        "Monika Moniki Monice Monikę Moniką Moniko",
        "Marta Marty Marcie Martę Martą Marto",
        "Bartek Bartka Bartkowi Bartkiem",
        "Górska Górskiej Górską",
        "Mróz Mroza Mrozowi Mrozem",
        "Szewczyk Szewczyka Szewczykiem",
    ],
)
def test_all_cases_of_a_polish_name_share_a_stem(forms: str) -> None:
    assert len({stem(form, "pl") for form in forms.split()}) == 1


def test_different_names_have_different_stems() -> None:
    names = [
        "Jan",
        "Janina",
        "Anna",
        "Maria",
        "Marek",
        "Marcin",
        "Kowalski",
        "Kowalczyk",
        "Nowak",
        "Nowicki",
    ]
    assert len({stem(name, "pl") for name in names}) == len(names)


def test_the_parts_of_a_full_name_are_found_elsewhere() -> None:
    text = "Umowa z Janem Kowalskim. Panie Janie! J. Kowalski, kowalstwo, Janina."
    found = other_mentions(text, [Span(8, 23, Kind.PERSON)], "pl")
    assert [text[s.start : s.end] for s in found] == ["Janem", "Kowalskim", "Janie", "J. Kowalski"]


def test_a_single_word_does_not_spread() -> None:
    assert other_mentions("Will you? Will", [Span(0, 4, Kind.PERSON)], "en") == []


def test_initials_and_order_do_not_matter_for_a_person() -> None:
    assert same_person("KOWALSKI Jan", "Janowi Kowalskiemu", "pl")
    assert same_person("J. Kowalski", "Jan Kowalski", "pl")
    assert not same_person("Anna Kowalska", "Jan Kowalski", "pl")


def test_long_texts_are_cut_at_line_breaks_with_an_overlap() -> None:
    text = "".join(f"line number {i}\n" for i in range(300))
    pieces = list(chunks(text, 500, 100))
    assert all(text[start : start + len(piece)] == piece for start, piece in pieces)
    assert all(start == 0 or text[start - 1] == "\n" for start, _ in pieces)
    covered = {i for start, piece in pieces for i in range(start, start + len(piece))}
    assert covered == set(range(len(text)))


def test_tokens_are_joined_and_numbers_get_their_kind() -> None:
    text = "Jan Nowak 44051401359"
    tokens = [Span(0, 3, Kind.PERSON), Span(4, 9, Kind.PERSON), Span(10, 21, Kind.BANK_ACCOUNT)]
    assert join_tokens(text, tokens) == [Span(0, 9, Kind.PERSON), Span(10, 21, Kind.NATIONAL_ID)]
    assert kind_of_number("4111 1111 1111 1111") is Kind.CARD
