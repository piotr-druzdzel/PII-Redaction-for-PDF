"""The two parts of the benchmark: one to choose thresholds on, one to measure on."""

from __future__ import annotations

from collections.abc import Iterator

from pdfpii.synth import templates_en, templates_pl
from pdfpii.synth.render import Document, render
from pdfpii.synth.world import World

TEMPLATES = {
    ("tuning", "en"): templates_en.TUNING,
    ("tuning", "pl"): templates_pl.TUNING,
    ("test", "en"): templates_en.TEST,
    ("test", "pl"): templates_pl.TEST,
}
SIZES = {"tuning": 5, "test": 12}


def corpus(part: str, per_template: int | None = None) -> Iterator[Document]:
    """The documents of one part, always the same ones."""
    count = SIZES[part] if per_template is None else per_template
    for (template_part, language), templates in TEMPLATES.items():
        if template_part != part:
            continue
        for template, write in templates.items():
            for number in range(1, count + 1):
                name = f"{part}-{language}-{template}-{number:02d}"
                yield render(write(World(name, language)), name, language, template)
