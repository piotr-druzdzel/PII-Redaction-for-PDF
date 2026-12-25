"""Draw every picture of the README from the results files and the synthetic documents.

uv run python scripts/figures.py
"""

from __future__ import annotations

import json
import textwrap
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pymupdf
from matplotlib.axes import Axes
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.figure import Figure
from matplotlib.patches import Patch
from numpy.typing import NDArray

from benchmark import Replay
from pdfpii import detectors, redact
from pdfpii.redact import TINTS, Style
from pdfpii.spans import Kind, Span
from pdfpii.synth.corpus import corpus
from pdfpii.synth.render import Document

ROOT = Path(__file__).resolve().parents[1]
IMAGES = ROOT / "images"
BLUE, ORANGE, AQUA, VIOLET = "#257de0", "#f47230", "#00b894", "#6a4ce2"
GREY, INK, MUTED = "#9c9c9c", "#191919", "#666666"
NAMES = {
    "rules": "Rules with checksums",
    "presidio": "Presidio + spaCy",
    "privacy-filter": "OpenAI Privacy Filter",
    "gliner": "GLiNER multi PII",
    "detars": "DeTars-PII",
    "gliner2": "GLiNER2-PII",
    "hybrid": "Hybrid (GLiNER)",
    "hybrid-gliner2": "Hybrid (GLiNER2)",
}
COLOURS = {
    "rules": INK, "presidio": GREY, "privacy-filter": ORANGE, "gliner": "#7fb3ee",
    "detars": "#c9a227", "gliner2": VIOLET, "hybrid": BLUE, "hybrid-gliner2": AQUA,
}  # fmt: skip
KIND_NAMES = {
    Kind.PERSON: "Names", Kind.ADDRESS: "Addresses", Kind.EMAIL: "E-mail", Kind.PHONE: "Phone",
    Kind.BIRTH_DATE: "Date of birth", Kind.NATIONAL_ID: "PESEL", Kind.TAX_ID: "NIP",
    Kind.BANK_ACCOUNT: "IBAN", Kind.CARD: "Card",
}  # fmt: skip

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans", "font.size": 10, "text.color": INK, "axes.labelcolor": MUTED,
        "xtick.color": MUTED, "ytick.color": INK, "axes.edgecolor": "#cccccc",
        "axes.spines.top": False, "axes.spines.right": False, "savefig.dpi": 150,
        "figure.facecolor": "white", "savefig.facecolor": "white",
    }
)  # fmt: skip


def load(name: str) -> Any:
    return json.loads((ROOT / "results" / name).read_text("utf-8"))


def save(figure: Figure, name: str) -> None:
    figure.savefig(IMAGES / name, bbox_inches="tight", pad_inches=0.15)
    plt.close(figure)
    print(f"Wrote images/{name}")


def headline(figure: Figure, title: str, subtitle: str = "", y: float = 1.0) -> None:
    height = figure.get_figheight()
    figure.text(0.01, y, title, fontsize=14, fontweight="bold", va="bottom", ha="left")
    if subtitle:
        figure.text(0.01, y - 0.08 / height, subtitle, fontsize=10, color=MUTED, va="top")


def picture(data: bytes, share: tuple[float, float]) -> NDArray[np.uint8]:
    """The first page between two heights, given as shares of the page."""
    with pymupdf.open(stream=data) as document:
        page = document[0]
        clip = pymupdf.Rect(28, page.rect.height * share[0], 567, page.rect.height * share[1])
        pixels = page.get_pixmap(dpi=200, clip=clip)
    return np.frombuffer(pixels.samples, np.uint8).reshape(pixels.height, pixels.width, 3)


def panel(axes: Axes, image: NDArray[np.uint8], title: str, colour: str) -> None:
    axes.imshow(image)
    axes.set_xticks([])
    axes.set_yticks([])
    for spine in axes.spines.values():
        spine.set_visible(True)
        spine.set_color("#cccccc")
    axes.set_title(title, fontsize=11.5, fontweight="bold", color=colour, loc="left", pad=8)


def document_named(name: str) -> Document:
    return next(document for document in corpus("test") if document.name == name)


def hybrid_findings(document: Document) -> list[Span]:
    """What the hybrid found in the benchmark, from the committed predictions."""
    model = Replay(load("predictions.json")["runs"]["hybrid/gliner"])
    saved = model.saved[document.name]
    return detectors.Hybrid(model).assemble(document.text, saved, document.language)


def legend_of_kinds(figure: Figure, spans: list[Span], y: float) -> None:
    present = [kind for kind in Kind if any(span.kind is kind for span in spans)]
    figure.legend(
        handles=[Patch(color=TINTS[kind], alpha=0.75) for kind in present],
        labels=[KIND_NAMES[kind] for kind in present],
        loc="lower center", ncol=len(present), frameon=False, fontsize=9.5,
        bbox_to_anchor=(0.5, y),
    )  # fmt: skip


def hero() -> None:
    document = document_named("test-en-invoice-06")
    spans = hybrid_findings(document)
    share = (0.0, 0.52)
    figure, axes = plt.subplots(1, 3, figsize=(15, 4.9), layout="constrained")
    removed, _ = redact.redact(document.pdf, spans, Style.BOX, document.language)
    panel(
        axes[0],
        picture(document.pdf, share),
        "1  A document with personal data (all invented)",
        INK,
    )
    marked = picture(redact.highlight(document.pdf, spans), share)
    panel(axes[1], marked, "2  Found, coloured by type", BLUE)
    panel(axes[2], picture(removed, share), "3  Removed from the file, not painted over", INK)
    legend_of_kinds(figure, spans, -0.07)
    save(figure, "hero.png")


def pseudonyms() -> None:
    document = document_named("test-pl-e-mail-thread-05")
    spans = hybrid_findings(document)
    share = (0.05, 0.52)
    figure, axes = plt.subplots(1, 2, figsize=(12.5, 5.6), layout="constrained")
    result, _ = redact.redact(document.pdf, spans, Style.PSEUDONYM, document.language)
    panel(axes[0], picture(document.pdf, share), "A Polish e-mail thread", INK)
    panel(axes[1], picture(result, share), "The same person keeps the same label", BLUE)
    save(figure, "pseudonyms.png")


def copied_lines(data: bytes, top: float, bottom: float) -> list[str]:
    """What copy and paste gives for a part of the first page, line by line."""
    with pymupdf.open(stream=data) as document:
        page = document[0]
        lines: dict[int, list[tuple[float, str]]] = {}
        for x, y, _, _, word, *_ in page.get_text("words"):
            if page.rect.height * top < y < page.rect.height * bottom:
                lines.setdefault(round(y / 4), []).append((x, word))
    return [" ".join(word for _, word in sorted(lines[key])) for key in sorted(lines)]


def black_boxes() -> None:
    document = document_named("test-en-medical-referral-03")
    spans = document.truth
    painted = redact.draw_boxes(document.pdf, spans)
    removed, _ = redact.redact(document.pdf, spans, Style.BOX, document.language)
    share = (0.13, 0.42)
    figure, axes = plt.subplots(2, 2, figsize=(13, 6.7))
    figure.subplots_adjust(wspace=0.03, hspace=0.16)
    red, green = "#c0392b", "#0a7d5e"
    panel(axes[0, 0], picture(painted, share), "A rectangle drawn over the text", red)
    panel(axes[1, 0], picture(removed, share), "The text removed by pdfpii", green)
    for row, (data, colour, title) in enumerate(
        (
            (painted, red, "Select all, copy, paste: everything is still there"),
            (removed, green, "Select all, copy, paste: the values are gone"),
        )
    ):
        image, axis = axes[row]
        axis.set_box_aspect(image.images[0].get_size()[0] / image.images[0].get_size()[1])
        axis.set_facecolor("#f6f6f4")
        for spine in axis.spines.values():
            spine.set(visible=True, color="#cccccc")
        axis.set_xticks([])
        axis.set_yticks([])
        copied = [
            part
            for line in copied_lines(data, 0.17, share[1])
            for part in textwrap.wrap(line, 78, subsequent_indent="  ")
        ]
        axis.text(
            0.02, 0.95, "\n".join(copied), va="top", fontsize=7.4, family="DejaVu Sans Mono",
            color=red if row == 0 else INK, transform=axis.transAxes, linespacing=1.55,
        )  # fmt: skip
        axis.set_title(title, fontsize=11.5, fontweight="bold", loc="left", pad=8, color=colour)
    save(figure, "black-boxes.png")


def heatmap() -> None:
    results = load("benchmark.json")
    order = ["rules", "presidio", "privacy-filter", "gliner", "detars", "gliner2", "hybrid",
             "hybrid-gliner2"]  # fmt: skip
    counts = results["corpus"]["items_by_kind"]
    rows = [
        [
            results["detectors"][name]["items_leaked"],
            *results["detectors"][name]["by_kind"].values(),
        ]
        for name in order
    ]
    values = np.array(rows) * 100
    colours = LinearSegmentedColormap.from_list("leak", ["#f3f8f6", "#fbd9b8", ORANGE, "#a8320a"])
    figure, axes = plt.subplots(figsize=(11.5, 5))
    axes.imshow(values, cmap=colours, vmin=0, vmax=100, aspect="auto")
    for (row, column), value in np.ndenumerate(values):
        text = "0" if value == 0 else f"{value:.1f}" if value < 9.95 else f"{value:.0f}"
        axes.text(
            column, row, text, ha="center", va="center", fontsize=10.5,
            fontweight="bold" if column == 0 else "normal", color="white" if value > 55 else INK,
        )  # fmt: skip
    total = results["corpus"]["items"]
    labels = [f"All items\n{total:,}", *(f"{KIND_NAMES[k]}\n{counts[k]:,}" for k in Kind)]
    axes.set_xticks(range(len(labels)), labels, fontsize=9)
    axes.set_yticks(range(len(order)), [NAMES[name] for name in order], fontsize=10.5)
    axes.xaxis.tick_top()
    axes.tick_params(length=0)
    for spine in axes.spines.values():
        spine.set_visible(False)
    axes.set_xticks(np.arange(1, len(labels)) - 0.5, minor=True)
    axes.set_yticks(np.arange(1, len(order)) - 0.5, minor=True)
    axes.grid(which="minor", color="white", linewidth=2)
    axes.tick_params(which="minor", length=0)
    axes.axvline(0.5, color="white", linewidth=7)
    axes.axhline(5.5, color="white", linewidth=7)
    headline(
        figure,
        "Every tool alone has a blind spot; rules and a model cover each other",
        "Share of items with anything left to read, in %. Second line: number of items in the "
        "held-out part.",
        1.06,
    )
    save(figure, "leaks-by-type.png")


def trade_off() -> None:
    results = load("benchmark.json")
    figure, axes = plt.subplots(figsize=(10.5, 6))
    offsets = {
        "presidio": (-9, -4), "privacy-filter": (0, -18), "gliner": (-9, -9), "detars": (2, 9),
        "gliner2": (5, 7), "hybrid": (4, 8), "hybrid-gliner2": (5, 8),
    }  # fmt: skip
    for name, offset in offsets.items():
        curve = results["curves"][name]
        x = [100 * point["ordinary_hidden"] for point in curve]
        y = [100 * point["items_leaked"] for point in curve]
        hybrid = name.startswith("hybrid")
        axes.plot(x, y, color=COLOURS[name], linewidth=2.2 if hybrid else 1.4, alpha=0.75)
        chosen = results["detectors"][name]
        point = (100 * chosen["ordinary_hidden"], 100 * chosen["items_leaked"])
        axes.scatter(
            *point, s=90 if hybrid else 60, color=COLOURS[name], edgecolor="white", zorder=5
        )
        axes.annotate(
            NAMES[name], point, xytext=offset, textcoords="offset points", fontsize=10,
            color=COLOURS[name], fontweight="bold" if hybrid else "normal",
            ha="right" if name in ("gliner", "presidio") else "left",
        )  # fmt: skip
    axes.set_xscale("log")
    ticks = [0.2, 0.5, 1, 2, 5, 10, 20]
    axes.set_xticks(ticks, [f"{tick:g}" for tick in ticks])
    axes.minorticks_off()
    axes.set_xlim(0.17, 25)
    axes.set_ylim(-1, 45)
    axes.set_xlabel("Ordinary text hidden by mistake, % of letters and digits (logarithmic)")
    axes.set_ylabel("Personal data left to read, % of items")
    axes.grid(color="#eeeeee")
    axes.set_axisbelow(True)
    headline(
        figure,
        "The hybrids leak least and hide little that is harmless",
        "Lines: all thresholds from 0.05 to 0.9. Dots: the setting chosen on the tuning part. "
        "Best is bottom left.",
        0.95,
    )
    save(figure, "leak-against-over-redaction.png")


def layers() -> None:
    results = load("benchmark.json")["layers"]
    labels = {
        "model alone": "GLiNER alone, at the threshold\nof the hybrid",
        "+ rules with checksums": "+ rules with checksums",
        "+ repeated values": "+ every repetition of a found value",
        "+ parts of full names": "+ every part of a found full name,\nin any grammatical case",
    }
    figure, axes = plt.subplots(figsize=(10.5, 3.6))
    figure.subplots_adjust(left=0.29)
    for row, (name, label) in enumerate(labels.items()):
        value = 100 * results[name]["items_leaked"]
        low, high = (100 * x for x in results[name]["items_leaked_interval"])
        last = row == len(labels) - 1
        axes.barh(row, value, color=BLUE if last else "#b9d3f3", height=0.62)
        axes.plot([low, high], [row, row], color=INK, linewidth=1.2)
        axes.text(high + 0.8, row, f"{value:.1f}%", va="center", fontweight="bold")
        axes.text(-0.6, row, label, va="center", ha="right", fontsize=10)
    axes.set_yticks([])
    axes.invert_yaxis()
    axes.set_xlim(0, 46)
    axes.set_xlabel("Personal data left to read, % of items, with 95% intervals")
    axes.spines["left"].set_visible(False)
    headline(figure, "The biggest step is reading the document as a whole", y=0.94)
    save(figure, "layers.png")


def public_document() -> None:
    results = load("public_document.json")["detectors"]
    order = sorted(
        results, key=lambda name: -sum(results[name][x]["ordinary_hidden"] for x in ("en", "pl"))
    )
    figure, axes = plt.subplots(figsize=(10.5, 4.6))
    for row, name in enumerate(order):
        for shift, language, colour in ((-0.19, "en", BLUE), (0.19, "pl", ORANGE)):
            entry = results[name][language]
            value = 100 * entry["ordinary_hidden"]
            axes.barh(row + shift, value, height=0.34, color=colour)
            axes.text(
                value + 0.08, row + shift,
                f"{value:.2f}%  ({entry['findings']:,} findings)", va="center", fontsize=9,
            )  # fmt: skip
    axes.set_yticks(range(len(order)), [NAMES[name] for name in order])
    axes.invert_yaxis()
    axes.tick_params(axis="y", length=0)
    axes.spines["left"].set_visible(False)
    axes.set_xlabel("Ordinary text hidden by mistake, % of letters and digits")
    axes.legend(
        handles=[Patch(color=BLUE), Patch(color=ORANGE)],
        labels=["English edition", "Polish edition"], frameon=False, loc="lower right",
    )  # fmt: skip
    top = max(100 * results[n][x]["ordinary_hidden"] for n in results for x in ("en", "pl"))
    axes.set_xlim(0, top * 1.28)
    headline(
        figure,
        "In a legal text some tools see people everywhere",
        "The Digital Services Act, 102 pages in each language, names two people: its signatories.",
        0.98,
    )
    save(figure, "public-document.png")


def main() -> None:
    IMAGES.mkdir(exist_ok=True)
    hero()
    pseudonyms()
    black_boxes()
    heatmap()
    trade_off()
    layers()
    public_document()


if __name__ == "__main__":
    main()
