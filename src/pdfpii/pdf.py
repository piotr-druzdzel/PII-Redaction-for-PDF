"""Reading the text of a PDF file together with the place of every character."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pymupdf

# Without the clip flags PyMuPDF also returns text outside the visible page. It is as easy to
# extract as any other text, so the detectors have to see it.
TEXT_FLAGS = pymupdf.TEXT_PRESERVE_WHITESPACE


@dataclass(frozen=True)
class Place:
    """Where a character is: the page, the line on that page, its box and its text colour."""

    page: int
    line: int
    box: tuple[float, float, float, float]
    colour: int
    upright: bool


@dataclass(frozen=True)
class TextLayer:
    """The text of a document. `places[i]` belongs to `text[i]`; line breaks have no place."""

    text: str
    places: list[Place | None]
    pages: int

    def page_of(self, position: int) -> int:
        for place in self.places[position:]:
            if place is not None:
                return place.page
        return self.pages - 1


def show_hidden_layers(document: pymupdf.Document) -> bool:
    """Make every optional-content layer visible, because hidden layers are skipped on reading."""
    catalog = document.pdf_catalog()
    if document.xref_get_key(catalog, "OCProperties")[0] == "null":
        return False
    document.xref_set_key(catalog, "OCProperties", "null")
    return True


def read_text(document: pymupdf.Document) -> TextLayer:
    """The text in the order of the file, one line per line, a blank line between pages."""
    characters: list[str] = []
    places: list[Place | None] = []
    for number, page in enumerate(document):
        if characters:
            characters.append("\n")
            places.append(None)
        line_number = 0
        for block in page.get_text("rawdict", flags=TEXT_FLAGS)["blocks"]:
            for line in block.get("lines", ()):
                upright = abs(line["dir"][0] - 1) < 1e-3
                for span in line["spans"]:
                    for character in span["chars"]:
                        characters.append(character["c"])
                        box = character["bbox"]
                        places.append(Place(number, line_number, box, span["color"], upright))
                characters.append("\n")
                places.append(None)
                line_number += 1
    return TextLayer("".join(characters), places, document.page_count)


def read_file(path: Path) -> TextLayer:
    with pymupdf.open(path) as document:
        show_hidden_layers(document)
        return read_text(document)
