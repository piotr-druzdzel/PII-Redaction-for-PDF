"""Removing text from a PDF file for good, and proof that it is gone.

A black rectangle drawn over a name leaves the name in the file, and copy and paste brings it
back. Here the characters themselves are deleted, together with every other place where a PDF file
can keep them, and the result is read again by a second, independent library.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import pairwise

import pymupdf
import pypdfium2

from pdfpii.names import same_person
from pdfpii.pdf import Place, TextLayer, read_text, show_hidden_layers
from pdfpii.spans import Kind, Span, merge, repeat_pattern, with_repeats

# How far beside the paper text is looked for, in points. PDF pages are at most 14,400 wide.
BESIDE = 5000
BLACK, WHITE = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)
# Background and text of the labels that replace a value.
TINTS: dict[Kind, tuple[float, float, float]] = {
    Kind.PERSON: (0.145, 0.490, 0.878),
    Kind.ADDRESS: (0.416, 0.298, 0.886),
    Kind.EMAIL: (0.000, 0.722, 0.580),
    Kind.PHONE: (0.957, 0.447, 0.188),
    Kind.BIRTH_DATE: (0.827, 0.184, 0.420),
    Kind.NATIONAL_ID: (0.545, 0.341, 0.165),
    Kind.TAX_ID: (0.700, 0.560, 0.100),
    Kind.BANK_ACCOUNT: (0.200, 0.420, 0.450),
    Kind.CARD: (0.400, 0.400, 0.400),
}


class Style(StrEnum):
    """What takes the place of a removed value."""

    BOX = "box"
    LABEL = "label"
    PSEUDONYM = "pseudonym"


class LeakError(RuntimeError):
    """Something that should be gone can still be read from the file."""


@dataclass(frozen=True)
class Report:
    """What a redaction did."""

    removed: tuple[Span, ...]
    pages: int
    pages_without_text: tuple[int, ...]


def pseudonyms(text: str, spans: Sequence[Span], language: str) -> list[str]:
    """A label for every span: the same value gets the same number, in any grammatical case.

    A lone first name or surname joins a full name if it fits exactly one of them.
    """
    known: dict[Kind, list[str]] = {kind: [] for kind in Kind}

    def number(span: Span) -> int:
        value = " ".join(text[span.start : span.end].split())
        values = known[span.kind]
        if span.kind is Kind.PERSON:
            fits = [i for i, other in enumerate(values) if same_person(value, other, language)]
        else:
            key = re.sub(r"\W", "", value).casefold()
            fits = [i for i, x in enumerate(values) if re.sub(r"\W", "", x).casefold() == key]
        if len(fits) == 1:
            return fits[0] + 1
        values.append(value)
        return len(values)

    # Full names come first, so that a first name in a salutation can refer to them.
    order = sorted(
        range(len(spans)),
        key=lambda i: -len(text[spans[i].start : spans[i].end].split()),
    )
    groups = {i: number(spans[i]) for i in order}
    # Number the groups in the order of reading.
    seen: dict[Kind, list[int]] = {kind: [] for kind in Kind}
    labels = []
    for i, span in enumerate(spans):
        if groups[i] not in seen[span.kind]:
            seen[span.kind].append(groups[i])
        labels.append(f"[{span.kind}_{seen[span.kind].index(groups[i]) + 1}]")
    return labels


def _runs(layer: TextLayer, span: Span) -> list[tuple[int, pymupdf.Rect]]:
    """The page and the box of every line of a span."""
    runs: list[tuple[int, pymupdf.Rect]] = []
    last: Place | None = None
    for place in layer.places[span.start : span.end]:
        if place is None:
            last = None
            continue
        box = pymupdf.Rect(place.box)
        if last and place.upright and (place.page, place.line) == (last.page, last.line):
            runs[-1] = (place.page, runs[-1][1] | box)
        else:
            runs.append((place.page, box))
        last = place
    return runs


def _delete(page: pymupdf.Page, boxes: Iterable[pymupdf.Rect]) -> None:
    """Delete the characters inside the boxes, and the pixels of pictures underneath."""
    boxes = list(boxes)
    for box in boxes:
        # A character goes if its box is touched at all, so neighbours must not be touched.
        core = pymupdf.Rect(box)
        core.x0, core.x1 = (
            box.x0 + min(0.2, box.width / 4),
            box.x1 - min(0.2, box.width / 4),
        )
        core.y0, core.y1 = box.y0 + box.height * 0.35, box.y1 - box.height * 0.35
        page.add_redact_annot(core, fill=False, cross_out=False)
    page.apply_redactions(
        images=pymupdf.PDF_REDACT_IMAGE_NONE,
        graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
        text=pymupdf.PDF_REDACT_TEXT_REMOVE,
    )
    if page.get_images():
        for box in boxes:
            page.add_redact_annot(box, fill=False, cross_out=False)
        page.apply_redactions(
            images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
            graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
            text=pymupdf.PDF_REDACT_TEXT_NONE,
        )


def _cover(page: pymupdf.Page, box: pymupdf.Rect, style: Style, kind: Kind, label: str) -> None:
    """Draw a black box, or a tinted box with a label in it."""
    height = box.height
    box = pymupdf.Rect(box.x0, box.y0 + height * 0.08, box.x1, box.y1 - height * 0.08)
    if style is Style.BOX:
        page.draw_rect(box, color=None, fill=BLACK, overlay=True)
        return
    page.draw_rect(box, color=None, fill=TINTS[kind], overlay=True)
    if not label:
        return
    font = pymupdf.Font("figbo")
    size = min(height * 0.62, box.width / max(font.text_length(label, 1), 0.1) * 0.94)
    writer = pymupdf.TextWriter(page.rect, color=WHITE)
    x = box.x0 + (box.width - font.text_length(label, size)) / 2
    writer.append((x, (box.y0 + box.y1) / 2 + size * 0.35), label, font=font, fontsize=size)
    writer.write_text(page)


def _strip(document: pymupdf.Document) -> None:
    """Remove everything besides the pages themselves that can carry personal data."""
    document.scrub(
        attached_files=True,
        clean_pages=True,
        embedded_files=True,
        hidden_text=False,  # It is read and redacted like any other text.
        javascript=True,
        metadata=True,
        redactions=False,
        remove_links=True,
        reset_fields=True,
        reset_responses=True,
        thumbnails=True,
        xml_metadata=True,
    )
    document.set_toc([])
    catalog = document.pdf_catalog()
    for key in (
        "StructTreeRoot",
        "MarkInfo",
        "Names",
        "OpenAction",
        "AA",
        "PieceInfo",
        "AcroForm",
    ):
        if document.xref_get_key(catalog, key)[0] != "null":
            document.xref_set_key(catalog, key, "null")
    for page in document:
        for annotation in list(page.annots() or ()):
            page.delete_annot(annotation)
        for key in ("PieceInfo", "AA", "Metadata"):
            if document.xref_get_key(page.xref, key)[0] != "null":
                document.xref_set_key(page.xref, key, "null")


def _prepare(document: pymupdf.Document) -> None:
    """Turn everything with text in it into ordinary, readable text on the page.

    Form fields and comments become part of the page, hidden layers become visible, and the page
    is widened until `_crop` is called, because text beside the paper can be extracted as well.
    """
    if document.needs_pass:
        raise ValueError("The file is protected with a password.")
    show_hidden_layers(document)
    document.bake(annots=True, widgets=True)
    for page in document:
        x0, y0, x1, y1 = page.mediabox
        page.set_mediabox((x0 - BESIDE, y0 - BESIDE, x1 + BESIDE, y1 + BESIDE))


def _crop(document: pymupdf.Document, source: bytes) -> None:
    """Show the same part of every page as the original file."""
    with pymupdf.open(stream=source, filetype="pdf") as original:
        for page, before in zip(document, original, strict=True):
            page.set_mediabox(before.mediabox)
            if before.cropbox != before.mediabox:
                page.set_cropbox(before.cropbox)


def open_for_reading(source: bytes) -> tuple[pymupdf.Document, TextLayer]:
    document = pymupdf.open(stream=source, filetype="pdf")
    _prepare(document)
    return document, read_text(document)


def redact(
    source: bytes,
    spans: Sequence[Span],
    style: Style = Style.BOX,
    language: str = "en",
) -> tuple[bytes, Report]:
    """Remove the spans from a PDF file and verify the result.

    The spans refer to the text of `open_for_reading`. Raises `LeakError` if a removed value can
    still be read, so an unsafe file is never returned.
    """
    document, layer = open_for_reading(source)
    spans = with_repeats(layer.text, merge(spans))
    values = {" ".join(layer.text[s.start : s.end].split()): s.kind for s in spans}
    labels = (
        pseudonyms(layer.text, spans, language)
        if style is Style.PSEUDONYM
        else [f"[{span.kind}]" for span in spans]
    )
    covers: dict[int, list[tuple[pymupdf.Rect, Kind, str]]] = {}
    for span, label in zip(spans, labels, strict=True):
        runs = _runs(layer, span)
        widest = max((box.width for _, box in runs), default=0)
        for page_number, box in runs:
            # A value on two lines gets its label once, where there is more room.
            shown, widest = (label, float("inf")) if box.width >= widest else ("", widest)
            covers.setdefault(page_number, []).append((box, span.kind, shown))
    for number, items in covers.items():
        _delete(document[number], [box for box, _, _ in items])
    _strip(document)
    _verify_places(document, covers)
    for number, items in covers.items():
        for box, kind, label in items:
            _cover(document[number], box, style, kind, label)
    if style is not Style.BOX:
        document.subset_fonts()
    _crop(document, source)
    empty = tuple(
        i + 1
        for i, page in enumerate(document)
        if not page.get_text().strip() and page.get_images()
    )
    result: bytes = document.tobytes(garbage=4, deflate=True, clean=True, no_new_id=False)
    pages = document.page_count
    document.close()
    verify(result, values)
    return result, Report(tuple(spans), pages, empty)


def _verify_places(
    document: pymupdf.Document, covers: dict[int, list[tuple[pymupdf.Rect, Kind, str]]]
) -> None:
    """Check that no character is left where a value was, however short the value was."""
    after = read_text(document)
    for character, place in zip(after.text, after.places, strict=True):
        if place is None or character.isspace():
            continue
        for box, kind, _ in covers.get(place.page, ()):
            core = pymupdf.Rect(box.x0, box.y0 + box.height / 4, box.x1, box.y1 - box.height / 4)
            if core.contains(_middle(place)):
                raise LeakError(f"Text of the type {kind} survived on page {place.page + 1}.")


def _texts(data: bytes) -> Iterable[tuple[str, str]]:
    """Everything readable in a file: its text by two libraries, and its raw objects."""
    with pymupdf.open(stream=data) as document:
        show_hidden_layers(document)
        yield "the text (MuPDF)", read_text(document).text
        yield (
            "the metadata",
            "\n".join(str(v) for v in (document.metadata or {}).values()),
        )
        yield "the bookmarks", "\n".join(str(entry[1]) for entry in document.get_toc())
        for xref in range(1, document.xref_length()):
            kind = document.xref_get_key(xref, "Subtype")[1]
            if kind == "/Image" or document.xref_get_key(xref, "Length1")[0] != "null":
                continue
            yield f"object {xref}", document.xref_object(xref, compressed=True)
            if document.xref_is_stream(xref):
                raw = document.xref_stream(xref) or b""
                yield f"stream {xref}", raw.decode("latin-1")
                yield f"stream {xref}", raw.decode("utf-8", "ignore")
                yield f"stream {xref}", raw.decode("utf-16-be", "ignore")
    pdf = pypdfium2.PdfDocument(data)
    try:
        for page in pdf:
            yield "the text (PDFium)", page.get_textpage().get_text_range()
    finally:
        pdf.close()


def find_leaks(data: bytes, values: Mapping[str, Kind]) -> list[str]:
    """Where in the file any of the values can still be read. The values are not repeated."""
    patterns = [p for value, kind in values.items() if (p := repeat_pattern(value, kind))]
    return sorted({place for place, text in _texts(data) for p in patterns if p.search(text)})


def verify(data: bytes, values: Mapping[str, Kind]) -> None:
    if places := find_leaks(data, values):
        raise LeakError(f"A removed value can still be read in: {', '.join(places)}.")


def covered_text(data: bytes) -> list[tuple[int, str]]:
    """Text that is still in the file under a dark box: the classic failed redaction.

    Returns the page number and the text of every box. Light text on a dark box is a normal
    table header, so only dark text counts.
    """
    found = []
    with pymupdf.open(stream=data) as document:
        layer = read_text(document)
        for number, page in enumerate(document):
            boxes = [
                drawing["rect"]
                for drawing in page.get_drawings()
                if drawing.get("fill") and max(drawing["fill"]) < 0.3
            ]
            boxes += [
                annotation.rect
                for annotation in page.annots() or ()
                if (fill := annotation.colors.get("fill")) and max(fill) < 0.3
            ]
            for box in boxes:
                inside = [
                    i
                    for i, place in enumerate(layer.places)
                    if place
                    and place.page == number
                    and _is_dark(place.colour)
                    and box.contains(_middle(place))
                ]
                text = "".join(
                    layer.text[i] + (" " if j != i + 1 else "") for i, j in pairwise([*inside, -1])
                )
                if text.strip():
                    found.append((number + 1, " ".join(text.split())))
    return found


def _is_dark(colour: int) -> bool:
    return max(colour >> 16 & 255, colour >> 8 & 255, colour & 255) < 128


def _middle(place: Place) -> pymupdf.Point:
    x0, y0, x1, y1 = place.box
    return pymupdf.Point((x0 + x1) / 2, (y0 + y1) / 2)


def draw_boxes(source: bytes, spans: Sequence[Span]) -> bytes:
    """The wrong way, for demonstrations: black boxes on top of text that stays in the file."""
    document, layer = open_for_reading(source)
    for span in spans:
        for number, box in _runs(layer, span):
            document[number].draw_rect(box, color=None, fill=BLACK, overlay=True)
    _crop(document, source)
    data: bytes = document.tobytes(garbage=4, deflate=True)
    document.close()
    return data


def highlight(source: bytes, spans: Sequence[Span]) -> bytes:
    """Mark the spans in the colour of their type, to check them before anything is removed."""
    document, layer = open_for_reading(source)
    for span in spans:
        for number, box in _runs(layer, span):
            shape = document[number].new_shape()
            shape.draw_rect(box)
            shape.finish(
                color=TINTS[span.kind],
                fill=TINTS[span.kind],
                fill_opacity=0.28,
                width=0.7,
            )
            shape.commit(overlay=False)
    _crop(document, source)
    data: bytes = document.tobytes(garbage=4, deflate=True)
    document.close()
    return data
