"""Lays a draft out as an A4 document and keeps track of every marked item."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

import pymupdf

from pdfpii.pdf import read_text
from pdfpii.spans import Kind, Span
from pdfpii.synth.world import NEUTRAL, TRAP, Block, Draft

TAG = re.compile(r"⟦([A-Z_]+)\|([^⟧]*)⟧")
WIDTH, HEIGHT, MARGIN = 595.0, 842.0, 62.0
INK, MUTED, BLUE, PALE = (
    (0.1, 0.1, 0.1),
    (0.4, 0.4, 0.4),
    (0.145, 0.49, 0.88),
    (0.93, 0.95, 0.98),
)
STYLES = {
    "title": 17.0,
    "heading": 11.5,
    "text": 10.0,
    "right": 10.0,
    "small": 8.8,
    "table": 9.5,
}


@dataclass(frozen=True)
class Item:
    """A marked piece of text: personal data, a trap or a neutral company contact."""

    start: int
    end: int
    label: str


@dataclass(frozen=True)
class Document:
    """A rendered document: the file, its extracted text and what is where in that text."""

    name: str
    language: str
    template: str
    pdf: bytes
    text: str
    pages: int
    items: tuple[Item, ...]

    @property
    def truth(self) -> list[Span]:
        """The items of personal data."""
        return [
            Span(i.start, i.end, Kind(i.label))
            for i in self.items
            if i.label not in (TRAP, NEUTRAL)
        ]

    def marked(self, label: str) -> list[Item]:
        return [item for item in self.items if item.label == label]


@dataclass(frozen=True)
class Glyph:
    character: str
    item: int | None


class Layout:
    """Writes text line by line and logs each character in the order it is written."""

    def __init__(self) -> None:
        self.document = pymupdf.open()
        self.regular, self.bold = pymupdf.Font("figo"), pymupdf.Font("figbo")
        self.labels: list[str] = []
        self.log: list[Glyph] = []
        self.y = HEIGHT
        self.header: list[Glyph] = []
        self.footer: list[Glyph] = []
        self.page: pymupdf.Page | None = None

    def glyphs(self, marked: str) -> list[Glyph]:
        result: list[Glyph] = []
        position = 0
        for match in TAG.finditer(marked):
            result += [Glyph(c, None) for c in marked[position : match.start()]]
            self.labels.append(match[1])
            result += [Glyph(c, len(self.labels) - 1) for c in match[2]]
            position = match.end()
        return result + [Glyph(c, None) for c in marked[position:]]

    def width(self, line: list[Glyph], size: float, bold: bool = False) -> float:
        font = self.bold if bold else self.regular
        return float(font.text_length("".join(g.character for g in line), size))

    def wrap(self, glyphs: list[Glyph], room: float, size: float) -> Iterator[list[Glyph]]:
        """Break at spaces; a word that is wider than the line is broken anywhere."""
        line: list[Glyph] = []
        for glyph in glyphs:
            if glyph.character == "\n":
                yield line
                line = []
                continue
            line.append(glyph)
            if self.width(line, size) <= room or glyph.character == " ":
                continue
            space = max((i for i, g in enumerate(line) if g.character == " "), default=-1)
            cut = space + 1 if space > 0 else len(line) - 1
            yield line[:cut]
            line = line[cut:]
        yield line

    def new_page(self) -> None:
        self.page = self.document.new_page(width=WIDTH, height=HEIGHT)
        self.page.draw_rect((0, 0, WIDTH, 6), color=None, fill=BLUE)
        self.y = MARGIN + 28
        # Every page repeats the same items, so each repetition needs its own number.
        for marked, y in ((self.header, 36.0), (self.footer, HEIGHT - 30)):
            renumbered: dict[int, int] = {}
            line: list[Glyph] = []
            for glyph in marked:
                if glyph.item is not None and glyph.item not in renumbered:
                    self.labels.append(self.labels[glyph.item])
                    renumbered[glyph.item] = len(self.labels) - 1
                line.append(Glyph(glyph.character, renumbered.get(glyph.item or -1, glyph.item)))
            for number, part in enumerate(self.wrap(line, WIDTH - 2 * MARGIN, 8)):
                self.write(part, MARGIN, y + 10 * number, 8, colour=MUTED)

    def write(
        self,
        line: list[Glyph],
        x: float,
        y: float,
        size: float,
        bold: bool = False,
        colour: tuple[float, float, float] = INK,
    ) -> None:
        assert self.page is not None
        writer = pymupdf.TextWriter(self.page.rect, color=colour)
        content = "".join(g.character for g in line).rstrip()
        if content:
            writer.append((x, y), content, font=self.bold if bold else self.regular, fontsize=size)
            writer.write_text(self.page)
            self.log += line

    def need(self, space: float) -> None:
        if self.y + space > HEIGHT - MARGIN - 10:
            self.new_page()

    def block(self, block: Block) -> None:
        size = STYLES[block.style]
        if block.style == "table":
            self.table(block, size)
            return
        bold = block.style in ("title", "heading")
        self.y += {"title": 16, "heading": 8}.get(block.style, 0)
        for line in self.wrap(self.glyphs(block.text), WIDTH - 2 * MARGIN, size):
            self.need(size * 1.5)
            x = WIDTH - MARGIN - self.width(line, size) if block.style == "right" else MARGIN
            colour = {"title": BLUE, "small": MUTED}.get(block.style, INK)
            self.write(line, x, self.y, size, bold, colour)
            self.y += size * 1.45 if line else size * 0.8
        self.y += {"title": 12, "heading": 3}.get(block.style, 10)

    def table(self, block: Block, size: float) -> None:
        room = WIDTH - 2 * MARGIN
        for number, row in enumerate(block.rows):
            cells = [
                list(self.wrap(self.glyphs(cell), share * room - 12, size))
                for cell, share in zip(row, block.widths, strict=True)
            ]
            height = max(len(lines) for lines in cells) * size * 1.4 + 8
            self.need(height)
            assert self.page is not None
            top = self.y - size - 2
            box = (MARGIN, top, WIDTH - MARGIN, top + height)
            fill = PALE if number == 0 else None
            self.page.draw_rect(box, color=(0.8, 0.8, 0.8), fill=fill, width=0.6)
            x = MARGIN
            for lines, share in zip(cells, block.widths, strict=True):
                for i, line in enumerate(lines):
                    self.write(line, x + 6, self.y + 3 + i * size * 1.4, size, bold=number == 0)
                x += share * room
            self.y += height
        self.y += 16


def render(draft: Draft, name: str, language: str, template: str) -> Document:
    layout = Layout()
    layout.header, layout.footer = (
        layout.glyphs(draft.header),
        layout.glyphs(draft.footer),
    )
    layout.new_page()
    for block in draft.blocks:
        layout.block(block)
    layout.document.set_metadata({"title": TAG.sub(r"\2", _title(draft)), "producer": "pdfpii"})
    layout.document.subset_fonts()
    pdf = layout.document.tobytes(garbage=4, deflate=True, no_new_id=True)
    layout.document.close()
    with pymupdf.open(stream=pdf) as document:
        layer = read_text(document)
    return Document(
        name=name,
        language=language,
        template=template,
        pdf=pdf,
        text=layer.text,
        pages=layer.pages,
        items=_locate(layout, layer.text),
    )


def _title(draft: Draft) -> str:
    return next((block.text for block in draft.blocks if block.style == "title"), "")


def _locate(layout: Layout, extracted: str) -> tuple[Item, ...]:
    """Find every item in the extracted text, by matching the characters one by one."""
    written = [glyph for glyph in layout.log if not glyph.character.isspace()]
    positions = [i for i, character in enumerate(extracted) if not character.isspace()]
    if [g.character for g in written] != [extracted[i] for i in positions]:
        raise ValueError("The extracted text differs from the text that was written.")
    bounds: dict[int, tuple[int, int]] = {}
    for glyph, position in zip(written, positions, strict=True):
        if glyph.item is not None:
            start, _ = bounds.get(glyph.item, (position, position))
            bounds[glyph.item] = (start, position + 1)
    items = [Item(start, end, layout.labels[item]) for item, (start, end) in bounds.items()]
    return tuple(sorted(items, key=lambda item: item.start))
