"""How much does each detector hide in a real document with next to nothing to hide?

    uv run --extra models python scripts/public_document.py

The Digital Services Act of the European Union has 102 pages about platforms, providers and
recipients, and contains the names of two people, its signatories. Everything else that a detector
hides is over-redaction. The English and the Polish edition come from the Publications Office of
the European Union and are checked against their SHA-256 checksums. The report has counts only.
"""

from __future__ import annotations

import gc
import hashlib
import json
import urllib.request
from collections import Counter
from pathlib import Path

from pdfpii import detectors, redact

ROOT = Path(__file__).resolve().parents[1]
URL = "https://publications.europa.eu/resource/celex/32022R2065"
CHECKSUMS = {
    "en": "04b688f2ea13fc0f0e0f615b6835608405ee848b17892d26a1b69dcf1bae71a0",
    "pl": "cf346be0f6c6084b1196ad5a59114fe489e37b125dcd75f782c9db5fa8d08c2a",
}
SIGNATORIES = ("R. METSOLA", "M. BEK")


def download(language: str) -> bytes:
    path = ROOT / "data" / f"digital-services-act-{language}.pdf"
    if not path.exists():
        headers = {
            "Accept": "application/pdf",
            "Accept-Language": {"en": "eng", "pl": "pol"}[language],
            "User-Agent": "pdfpii",
        }
        request = urllib.request.Request(URL, headers=headers)
        with urllib.request.urlopen(request, timeout=120) as response:
            content: bytes = response.read()
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(content)
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != CHECKSUMS[language]:
        path.unlink()
        raise SystemExit(f"The checksum of {path.name} is wrong; the file was deleted.")
    return content


def main() -> None:
    import torch

    torch.set_num_threads(4)
    texts, pages = {}, {}
    for language in CHECKSUMS:
        document, layer = redact.open_for_reading(download(language))
        document.close()
        texts[language], pages[language] = layer.text, layer.pages
    report: dict[str, object] = {"pages": pages}
    rows: dict[str, dict[str, object]] = {}
    for name in detectors.NAMES:
        detector = detectors.load(name)
        rows[name] = {}
        for language, text in texts.items():
            spans = detector.find(text, language)
            hidden = {i for span in spans for i in range(span.start, span.end)}
            names = {
                i
                for name_ in SIGNATORIES
                for i in range(text.index(name_), text.index(name_) + len(name_))
            }
            ordinary = [i for i, c in enumerate(text) if c.isalnum() and i not in names]
            rows[name][language] = {
                "findings": len([s for s in spans if names.isdisjoint(range(s.start, s.end))]),
                "findings_by_kind": Counter(
                    str(s.kind) for s in spans if names.isdisjoint(range(s.start, s.end))
                ),
                "ordinary_hidden": round(sum(i in hidden for i in ordinary) / len(ordinary), 5),
                "signatories_hidden": sum(
                    all(
                        i in hidden
                        for i in range(text.index(n), text.index(n) + len(n))
                        if text[i].isalnum()
                    )
                    for n in SIGNATORIES
                ),
            }
            print(name, language, rows[name][language], flush=True)
        del detector
        gc.collect()
    report["detectors"] = rows
    path = ROOT / "results" / "public_document.json"
    path.write_text(json.dumps(report, indent=1) + "\n", "utf-8")


if __name__ == "__main__":
    main()
