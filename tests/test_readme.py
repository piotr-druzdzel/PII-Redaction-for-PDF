"""The README quotes numbers from the results files.

Each expected snippet below is built from the results, so a new run that changes a number makes
this test fail until the README says the same.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text("utf-8")

NAMES = {
    "rules": "Rules with checksums",
    "presidio": "Presidio + spaCy",
    "privacy-filter": "OpenAI Privacy Filter",
    "gliner": "GLiNER multi PII",
    "detars": "DeTars-PII",
    "gliner2": "GLiNER2-PII",
    "hybrid": "Hybrid (GLiNER), the default",
    "hybrid-gliner2": "Hybrid (GLiNER2)",
}


def load(name: str) -> Any:
    return json.loads((ROOT / "results" / name).read_text("utf-8"))


BENCHMARK, TUNING, LAW = load("benchmark.json"), load("tuning.json"), load("public_document.json")
DETECTORS, LAYERS = BENCHMARK["detectors"], BENCHMARK["layers"]
MODELS = [name for name in NAMES if name != "rules" and "hybrid" not in name]


def percent(value: float, digits: int = 1) -> str:
    return f"{100 * value:.{digits}f}%"


def interval(pair: list[float]) -> str:
    return f"{100 * pair[0]:.1f} to {100 * pair[1]:.1f}"


def leaked(name: str) -> str:
    return percent(DETECTORS[name]["items_leaked"])


def hidden(name: str) -> str:
    return percent(DETECTORS[name]["ordinary_hidden"])


def in_the_law(name: str) -> str:
    row = LAW["detectors"][name]
    return " and ".join(percent(row[language]["ordinary_hidden"]) for language in ("en", "pl"))


def table_row(name: str) -> str:
    row = DETECTORS[name]
    cells = [
        NAMES[name],
        f"{leaked(name)} ({interval(row['items_leaked_interval'])})",
        f"{hidden(name)} ({interval(row['ordinary_hidden_interval'])})",
        percent(row["traps_hit"], 0),
        f"{row['seconds_per_page']:.2f}" if name != "rules" else "under 0.01",
    ]
    return "| " + " | ".join(f"**{c}**" if name == "hybrid" else c for c in cells) + " |"


def against_the_default(name: str) -> str:
    row = BENCHMARK["more_leaked_than_the_hybrid"][name]
    low, high = row["interval"]
    return f"({100 * row['difference']:+.1f} points, {100 * low:+.1f} to {100 * high:+.1f})"


def price_of_no_rules() -> float:
    """The least ordinary text a model alone must hide to leak as little as the hybrid."""
    goal = DETECTORS["hybrid"]["items_leaked"]
    curves = [point for name in MODELS for point in BENCHMARK["curves"][name]]
    prices = [point["ordinary_hidden"] for point in curves if point["items_leaked"] <= goal]
    return float(min(prices))


def snippets() -> list[str]:
    corpus, kinds = BENCHMARK["corpus"], BENCHMARK["corpus"]["items_by_kind"]
    alone = sorted(DETECTORS[name]["items_leaked"] for name in MODELS)
    whole = [percent(row["items_leaked"]) for row in LAYERS.values()]
    left = BENCHMARK["leaks_of_the_hybrid"]
    by_kind = {name: row["by_kind"] for name, row in DETECTORS.items()}
    return [
        *map(table_row, NAMES),
        # In short
        f"On {corpus['documents']} test documents with {corpus['items']:,} pieces of personal data",
        f"leave between {percent(alone[0])} and {percent(alone[-1])} of them readable",
        f"together leave {leaked('hybrid')}** (95% interval "
        f"{interval(DETECTORS['hybrid']['items_leaked_interval'])}) and hide {hidden('hybrid')}",
        f"cuts the leaks from {whole[2]} to {whole[3]}",
        f"the default hides {in_the_law('hybrid')} of the ordinary text",
        f"OpenAI Privacy Filter {in_the_law('privacy-filter')}.",
        # Which tool when
        f"Leaves {leaked('hybrid')} of the items, hides {hidden('hybrid')} of the ordinary text",
        f"Leaves {leaked('hybrid-gliner2')}, hides {hidden('hybrid-gliner2')}",
        f"Hide {in_the_law('privacy-filter').split(' and ')[0]} and "
        f"{in_the_law('detars').split(' and ')[1]} of a law by mistake, but leave "
        f"{leaked('privacy-filter')} and {leaked('detars')} of the items in letters",
        # Findings
        f"Presidio misses {percent(by_kind['presidio']['ADDRESS'], 0)} of the addresses",
        f"GLiNER {percent(by_kind['gliner']['BANK_ACCOUNT'], 0)} of the IBANs",
        f"GLiNER2 {percent(by_kind['gliner2']['NATIONAL_ID'], 0)} of the PESEL numbers",
        f"the hybrid misses only names, {percent(by_kind['hybrid']['PERSON'])}",
        f"{corpus['documents']} held-out documents. Look-alikes: {corpus['traps']} pieces of",
        f"No model alone gets down to the leaks of the default without hiding at least "
        f"{percent(price_of_no_rules())} of the ordinary text",
        against_the_default("gliner2"),
        against_the_default("hybrid-gliner2"),
        f"{left['never_in_full']} of the {left['items']} items",
        f"GLiNER alone leaves {whole[0]}, with rules {whole[1]}, with repeated values {whole[2]}, "
        f"with parts of full names {whole[3]}",
        f"has {LAW['pages']['en']} pages",
        f"{in_the_law('hybrid')} of the ordinary text disappear",
        f"Filter hides {in_the_law('privacy-filter')}. In English it finds both signatories",
        f"finds them in both languages and hides {in_the_law('detars')}",
        # Method
        f"{TUNING['documents']} tuning and {corpus['documents']} test documents",
        f"{corpus['items']:,} items in the test part: {kinds['PERSON']:,} names, "
        f"{kinds['ADDRESS']} addresses, {kinds['EMAIL']} e-mail addresses, {kinds['PHONE']} phone "
        f"numbers, {kinds['BIRTH_DATE']} dates of birth, {kinds['NATIONAL_ID']} PESEL and "
        f"{kinds['TAX_ID']} NIP numbers, {kinds['BANK_ACCOUNT']} IBANs and {kinds['CARD']} card",
        f"{TUNING['settings_tried']} combinations of labels",
        # Limits
        f"leaves {percent(TUNING['chosen']['hybrid']['items_leaked'])} on the tuning templates and "
        f"{leaked('hybrid')} on the test templates",
    ]


@pytest.mark.parametrize("snippet", snippets())
def test_the_readme_quotes_the_results(snippet: str) -> None:
    assert snippet in README


def test_what_the_readme_says_in_words() -> None:
    rules, hybrid = DETECTORS["rules"]["by_kind"], DETECTORS["hybrid"]["by_kind"]
    numbers = ("EMAIL", "PHONE", "NATIONAL_ID", "TAX_ID", "BANK_ACCOUNT", "CARD")
    assert all(rules[kind] == 0 for kind in numbers)
    assert rules["PERSON"] == rules["ADDRESS"] == 1
    assert [kind for kind, share in hybrid.items() if share] == ["PERSON"]
    signatories = {
        name: [row[language]["signatories_hidden"] for language in ("en", "pl")]
        for name, row in LAW["detectors"].items()
    }
    assert signatories["privacy-filter"] == [2, 0]
    assert signatories["detars"] == [2, 2]
    most = [
        max(LAW["detectors"], key=lambda name: LAW["detectors"][name][language]["ordinary_hidden"])
        for language in ("en", "pl")
    ]
    assert most == ["hybrid", "gliner"]
    assert LAW["pages"]["en"] == LAW["pages"]["pl"]
    # Every model alone leaks more than the hybrid; only for GLiNER2 the interval includes zero.
    more = BENCHMARK["more_leaked_than_the_hybrid"]
    assert [name for name in MODELS if more[name]["interval"][0] <= 0] == ["gliner2"]


def test_every_link_to_a_file_works() -> None:
    links = re.findall(r"\]\((?!https?://|#)([^)]+)\)", README)
    assert links
    assert [link for link in links if not (ROOT / link).exists()] == []
