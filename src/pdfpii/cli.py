"""The command line: `pdfpii find`, `pdfpii redact`, `pdfpii check` and `pdfpii sample`."""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from pdfpii import detectors, redact
from pdfpii.spans import Kind
from pdfpii.synth.corpus import corpus


def _find(arguments: argparse.Namespace) -> int:
    document, layer = redact.open_for_reading(arguments.file.read_bytes())
    document.close()
    spans = detectors.load(arguments.detector).find(layer.text, arguments.language)
    for kind, count in sorted(Counter(span.kind for span in spans).items()):
        pages = sorted({layer.page_of(s.start) + 1 for s in spans if s.kind == kind})
        print(f"{kind:<13} {count:>4}   pages {', '.join(map(str, pages))}")
    if arguments.show:
        for span in spans:
            value = " ".join(layer.text[span.start : span.end].split())
            print(f"page {layer.page_of(span.start) + 1}  {span.kind:<13} {value}")
    print(f"{len(spans)} items on {layer.pages} pages")
    return 0


def _redact(arguments: argparse.Namespace) -> int:
    source = arguments.file.read_bytes()
    if arguments.output.exists() and arguments.output.samefile(arguments.file):
        print("The output must be another file than the input.", file=sys.stderr)
        return 2
    document, layer = redact.open_for_reading(source)
    document.close()
    spans = detectors.load(arguments.detector).find(layer.text, arguments.language)
    keep = {Kind(name) for name in arguments.keep}
    spans = [span for span in spans if span.kind not in keep]
    try:
        result, report = redact.redact(
            source, spans, redact.Style(arguments.style), arguments.language
        )
    except redact.LeakError as error:
        print(f"FAILED, nothing was written. {error}", file=sys.stderr)
        return 1
    if report.pages_without_text and not arguments.allow_pictures:
        pages = ", ".join(map(str, report.pages_without_text))
        print(
            f"FAILED, nothing was written. Pages without text, probably scans: {pages}. Run text "
            "recognition first, or pass --allow-pictures if you have checked them yourself.",
            file=sys.stderr,
        )
        return 1
    arguments.output.write_bytes(result)
    counts = Counter(span.kind for span in report.removed)
    summary = ", ".join(f"{count} {kind}" for kind, count in sorted(counts.items())) or "nothing"
    print(f"Removed {summary} from {report.pages} pages.")
    print("Checked: the removed values cannot be extracted from the new file.")
    print("Now read the result yourself. No detector finds everything.")
    return 0


def _check(arguments: argparse.Namespace) -> int:
    found = redact.covered_text(arguments.file.read_bytes())
    for page, text in found:
        shown = text if arguments.show else f"{len(text)} characters"
        print(f"page {page}: a dark box covers text that can be copied ({shown})")
    if not found:
        print("No text was found under dark boxes.")
    return 1 if found else 0


def _sample(arguments: argparse.Namespace) -> int:
    arguments.folder.mkdir(parents=True, exist_ok=True)
    count = 0
    for document in corpus("test", arguments.number):
        (arguments.folder / f"{document.name}.pdf").write_bytes(document.pdf)
        count += 1
    print(f"Wrote {count} synthetic documents to {arguments.folder}")
    return 0


def parser() -> argparse.ArgumentParser:
    main_parser = argparse.ArgumentParser(
        prog="pdfpii", description="Find and really remove personal data in PDF files."
    )
    commands = main_parser.add_subparsers(required=True, metavar="command")

    detection = argparse.ArgumentParser(add_help=False)
    detection.add_argument("file", type=Path, help="the PDF file to read")
    detection.add_argument(
        "--detector", choices=detectors.NAMES, default="hybrid", help="default: hybrid"
    )
    detection.add_argument("--language", choices=["en", "pl"], default="en", help="default: en")

    find = commands.add_parser("find", parents=[detection], help="count personal data by type")
    find.add_argument("--show", action="store_true", help="print the values too")
    find.set_defaults(run=_find)

    remove = commands.add_parser("redact", parents=[detection], help="remove personal data")
    remove.add_argument("output", type=Path, help="the new file")
    remove.add_argument(
        "--style",
        choices=[s.value for s in redact.Style],
        default="box",
        help="default: box",
    )
    remove.add_argument(
        "--keep", action="append", default=[], choices=[k.value for k in Kind], metavar="TYPE",
        help=f"leave this type in place; may be repeated ({', '.join(Kind)})",
    )  # fmt: skip
    remove.add_argument(
        "--allow-pictures",
        action="store_true",
        help="accept pages that are only pictures",
    )
    remove.set_defaults(run=_redact)

    check = commands.add_parser("check", help="look for text under dark boxes in any PDF file")
    check.add_argument("file", type=Path)
    check.add_argument("--show", action="store_true", help="print the text")
    check.set_defaults(run=_check)

    sample = commands.add_parser("sample", help="write synthetic documents to try the tool on")
    sample.add_argument("folder", type=Path)
    sample.add_argument("--number", type=int, default=1, help="documents per template, default: 1")
    sample.set_defaults(run=_sample)
    return main_parser


def main(arguments: Sequence[str] | None = None) -> int:
    options = parser().parse_args(arguments)
    try:
        result: int = options.run(options)
    except ModuleNotFoundError as error:
        print(
            f"The library {error.name} is missing. Install the models with `uv sync --extra "
            "models`, or choose --detector rules, which finds no names and no addresses.",
            file=sys.stderr,
        )
        return 2
    return result


if __name__ == "__main__":
    sys.exit(main())
