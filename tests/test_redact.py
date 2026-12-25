"""A removed value must be gone from every corner of the file, and everything else must stay."""

from __future__ import annotations

import io
from collections.abc import Callable

import pymupdf
import pytest

from pdfpii import redact, rules
from pdfpii.pdf import read_text
from pdfpii.redact import LeakError, Style
from pdfpii.spans import Kind, Span
from pdfpii.synth.corpus import corpus
from pdfpii.synth.render import Document

SECRET = "anna.nowak@example.org"
TEXT = f"Write to {SECRET} before noon."


@pytest.fixture(scope="module")
def documents() -> list[Document]:
    return list(corpus("test", 1))


def page_with(text: str = TEXT) -> pymupdf.Document:
    document = pymupdf.open()
    document.new_page().insert_text((72, 100), text)
    return document


def remove_secret(document: pymupdf.Document) -> bytes:
    data = document.tobytes()
    opened, layer = redact.open_for_reading(data)
    opened.close()
    result, _ = redact.redact(data, rules.find(layer.text))
    return result


def text_of(data: bytes) -> str:
    with pymupdf.open(stream=data) as document:
        return read_text(document).text


@pytest.mark.parametrize("style", list(Style))
def test_only_the_personal_data_disappears(documents: list[Document], style: Style) -> None:
    for document in documents:
        result, report = redact.redact(document.pdf, document.truth, style, document.language)
        removed = {i for s in report.removed for i in range(s.start, s.end)}
        kept = [c for i, c in enumerate(document.text) if i not in removed and not c.isspace()]
        after = text_of(result)
        if style is Style.BOX:
            assert "".join(after.split()) == "".join(kept)
        for span in document.truth:
            value = document.text[span.start : span.end]
            assert redact.find_leaks(result, {value: span.kind}) == []


def test_a_drawn_box_does_not_remove_anything(documents: list[Document]) -> None:
    document = documents[0]
    boxed = redact.draw_boxes(document.pdf, document.truth)
    assert text_of(boxed) == document.text
    covered = " ".join(text for _, text in redact.covered_text(boxed))
    for span in document.truth:
        assert document.text[span.start : span.end].split()[0] in covered
    with pytest.raises(LeakError):
        redact.verify(boxed, {document.text[s.start : s.end]: s.kind for s in document.truth})


def test_a_real_redaction_leaves_nothing_under_the_boxes(
    documents: list[Document],
) -> None:
    result, _ = redact.redact(documents[0].pdf, documents[0].truth)
    assert redact.covered_text(result) == []


def _metadata(document: pymupdf.Document) -> None:
    document.set_metadata({"author": SECRET, "title": f"Letter to {SECRET}"})


def _xmp(document: pymupdf.Document) -> None:
    document.set_xml_metadata(f"<x:xmpmeta xmlns:x='adobe:ns:meta/'>{SECRET}</x:xmpmeta>")


def _bookmark(document: pymupdf.Document) -> None:
    document.set_toc([[1, f"Letter to {SECRET}", 1]])


def _attachment(document: pymupdf.Document) -> None:
    document.embfile_add("contacts.txt", SECRET.encode(), desc=SECRET)


def _note(document: pymupdf.Document) -> None:
    document[0].add_text_annot((200, 200), f"Ask {SECRET}")


def _comment_on_the_page(document: pymupdf.Document) -> None:
    document[0].add_freetext_annot((72, 200, 400, 230), f"Ask {SECRET}")


def _link(document: pymupdf.Document) -> None:
    link = {"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(72, 90, 200, 110)}
    document[0].insert_link({**link, "uri": f"mailto:{SECRET}"})


def _form_field(document: pymupdf.Document) -> None:
    widget = pymupdf.Widget()
    widget.field_type, widget.field_name = pymupdf.PDF_WIDGET_TYPE_TEXT, "contact"
    widget.rect, widget.field_value = pymupdf.Rect(72, 200, 400, 220), SECRET
    document[0].add_widget(widget)


def _invisible_text(document: pymupdf.Document) -> None:
    document[0].insert_text((72, 300), SECRET, render_mode=3)


def _white_text(document: pymupdf.Document) -> None:
    document[0].insert_text((72, 300), SECRET, color=(1, 1, 1))


def _hidden_layer(document: pymupdf.Document) -> None:
    layer = document.add_ocg("drafts", on=False)
    document[0].insert_text((72, 300), SECRET, oc=layer)


def _beyond_the_paper(document: pymupdf.Document) -> None:
    document[0].insert_text((72, 900), SECRET)


def _cropped_away(document: pymupdf.Document) -> None:
    document[0].insert_text((72, 300), SECRET)
    document[0].set_cropbox(pymupdf.Rect(0, 0, 595, 200))


def _second_page(document: pymupdf.Document) -> None:
    document.new_page().insert_text((72, 300), SECRET.upper())


@pytest.mark.parametrize(
    "hide",
    [
        _metadata, _xmp, _bookmark, _attachment, _note, _comment_on_the_page, _link, _form_field,
        _invisible_text, _white_text, _hidden_layer, _beyond_the_paper, _cropped_away,
        _second_page,
    ],
)  # fmt: skip
def test_no_hiding_place_survives(hide: Callable[[pymupdf.Document], None]) -> None:
    document = page_with()
    hide(document)
    before = document.tobytes()
    assert redact.find_leaks(before, {SECRET: Kind.EMAIL})
    result = remove_secret(document)
    assert redact.find_leaks(result, {SECRET: Kind.EMAIL}) == []
    assert SECRET.encode() not in result
    assert "before noon" in text_of(result)


def test_the_visible_part_of_the_page_stays_the_same() -> None:
    document = page_with()
    _cropped_away(document)
    with pymupdf.open(stream=remove_secret(document)) as after:
        assert after[0].rect == pymupdf.Rect(0, 0, 595, 200)


def test_replacement_text_for_screen_readers_is_checked() -> None:
    document = page_with()
    page = document[0]
    page.clean_contents()
    xref = page.get_contents()[0]
    marked = f"/Span <</ActualText ({SECRET})>> BDC\n".encode()
    document.update_stream(xref, marked + document.xref_stream(xref) + b"\nEMC")
    try:
        result = remove_secret(document)
    except LeakError:
        return
    assert redact.find_leaks(result, {SECRET: Kind.EMAIL}) == []


def test_earlier_revisions_of_the_file_are_gone(
    tmp_path: pytest.TempPathFactory,
) -> None:
    path = str(tmp_path / "letter.pdf")  # type: ignore[operator]
    page_with().save(path)
    with pymupdf.open(path) as document:
        document[0].insert_text((72, 200), "A later addition")
        document.saveIncr()
    with pymupdf.open(path) as document:
        result = remove_secret(document)
    assert result.count(b"%%EOF") == 1
    assert redact.find_leaks(result, {SECRET: Kind.EMAIL}) == []


def test_the_pixels_of_a_scan_are_blanked() -> None:
    drawn = page_with()
    picture = drawn[0].get_pixmap(dpi=100)
    scan = pymupdf.open()
    page = scan.new_page()
    page.insert_image(page.rect, pixmap=picture)
    page.insert_text((72, 100), TEXT, render_mode=3)  # what text recognition adds to a scan
    result = remove_secret(scan)
    with pymupdf.open(stream=result) as document:
        image = pymupdf.Pixmap(document, document[0].get_images()[0][0])
    box = drawn[0].search_for(SECRET)[0]
    scale = picture.width / drawn[0].rect.width
    middle = int((box.y0 + box.y1) / 2 * scale)
    left, right = int(box.x0 * scale) + 2, int(box.x1 * scale) - 2
    assert len({picture.pixel(x, middle) for x in range(left, right)}) > 1
    assert len({image.pixel(x, middle) for x in range(left, right)}) == 1


def test_a_page_that_is_only_a_picture_is_reported() -> None:
    document = page_with()
    picture = document[0].get_pixmap(dpi=50)
    page = document.new_page()
    page.insert_image(page.rect, stream=io.BytesIO(picture.tobytes()))
    _, report = redact.redact(document.tobytes(), [])
    assert report.pages_without_text == (2,)


def test_a_protected_file_is_refused() -> None:
    data = page_with().tobytes(
        encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="secret"
    )
    with pytest.raises(ValueError, match="password"):
        redact.open_for_reading(data)


def test_the_same_person_keeps_the_same_label() -> None:
    text = (
        "Jan Kowalski pisze. Umowa z Janem Kowalskim i Ewą Zięba. Panie Janie, dla J. Kowalskiego"
    )
    values = ["Jan Kowalski", "Janem Kowalskim", "Ewą Zięba", "Janie", "J. Kowalskiego"]
    spans = [Span(text.index(v), text.index(v) + len(v), Kind.PERSON) for v in values]
    labels = redact.pseudonyms(text, spans, "pl")
    assert labels == [
        "[PERSON_1]",
        "[PERSON_1]",
        "[PERSON_2]",
        "[PERSON_1]",
        "[PERSON_1]",
    ]


def test_an_ambiguous_first_name_gets_its_own_label() -> None:
    text = "Anna Nowak, Anna Mazur, Anna"
    spans = [
        Span(0, 10, Kind.PERSON),
        Span(12, 22, Kind.PERSON),
        Span(24, 28, Kind.PERSON),
    ]
    assert redact.pseudonyms(text, spans, "pl") == [
        "[PERSON_1]",
        "[PERSON_2]",
        "[PERSON_3]",
    ]
