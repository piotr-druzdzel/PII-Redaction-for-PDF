"""Run the benchmark: choose settings on the tuning part, then measure on the held-out part.

    uv run --extra models python scripts/benchmark.py tune      choose labels and thresholds
    uv run --extra models python scripts/benchmark.py predict   run every model on the test part
    uv run python scripts/benchmark.py score                    compute results/benchmark.json

Only `score` runs in the CI. It needs no model, because the predictions are committed.
"""

from __future__ import annotations

import gc
import hashlib
import json
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from pdfpii import detectors as d
from pdfpii import metrics as m
from pdfpii.names import parts, same_person
from pdfpii.spans import Kind, Span, with_repeats
from pdfpii.synth.corpus import corpus
from pdfpii.synth.render import Document
from pdfpii.synth.world import TRAP

RESULTS = Path(__file__).resolve().parents[1] / "results"
THREADS = 4
THRESHOLDS = (0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
SAMPLES = 2000
KINDS = list(Kind)


def label_sets(name: str) -> dict[str, dict[str, Kind | None]]:
    """The label sets that compete on the tuning part."""
    if name == d.Presidio.name:
        base = d.Presidio.LABELS
        return {
            "default": base,
            "without places": {**base, "LOCATION": None},
            "with dates": {**base, "DATE_TIME": Kind.BIRTH_DATE},
        }
    if name == d.PrivacyFilter.name:
        base = d.PrivacyFilter.LABELS
        return {
            "all labels": {**base, "private_date": Kind.BIRTH_DATE},
            "without dates": {**base, "private_date": None},
        }
    core = {
        "gliner": d.Gliner.CORE,
        "gliner2": d.Gliner2.CORE,
        "detars": d.DeTars.CORE,
    }[name]
    space = " " if name == "gliner" else "_"
    names = {f"first{space}name": Kind.PERSON, f"last{space}name": Kind.PERSON}
    city, organisation = {"city": Kind.ADDRESS}, {"organization": None}
    return {
        "core": core,
        "core, organisation": {**core, **organisation},
        "core, city": {**core, **city},
        "core, first and last name": {**core, **names},
        "core, first and last name, city": {**core, **names, **city},
        "core, first and last name, city, organisation": {
            **core,
            **names,
            **city,
            **organisation,
        },
    }


def evaluate(
    documents: Sequence[Document], find: Callable[[Document], list[Span]]
) -> list[m.DocumentResult]:
    return [m.score(document, find(document)) for document in documents]


def cost(results: Sequence[m.DocumentResult]) -> float:
    """What tuning minimises: characters leaked plus ordinary characters hidden, as shares."""
    return m.character_leak_rate(results) + m.over_redaction(results)


def _summary(results: Sequence[m.DocumentResult]) -> dict[str, float]:
    return {
        "items_leaked": round(m.leak_rate(results), 4),
        "characters_leaked": round(m.character_leak_rate(results), 4),
        "ordinary_hidden": round(m.over_redaction(results), 4),
        "cost": round(cost(results), 4),
    }


def tune() -> None:
    import torch

    torch.set_num_threads(THREADS)
    documents = list(corpus("tuning"))
    rows: list[dict[str, Any]] = []
    for name, detector_class in d.MODELS.items():
        print(f"Tuning {name}", flush=True)
        detector = detector_class()
        for set_name, labels in label_sets(name).items():
            detector.labels = labels
            for join in (False, True):
                raw = {}
                for document in documents:
                    text = document.text.replace("\n", " ") if join else document.text
                    raw[document.name] = detector.candidates(text, document.language)
                for threshold in THRESHOLDS:
                    detector.threshold = threshold
                    for kind, judge in (
                        (name, detector),
                        ("hybrid", d.Hybrid(detector)),
                    ):
                        results = evaluate(
                            documents,
                            lambda doc, judge=judge, raw=raw: judge.assemble(  # type: ignore[misc]
                                doc.text, raw[doc.name], doc.language
                            ),
                        )
                        rows.append(
                            {"detector": kind, "model": name, "labels": set_name,
                             "join_lines": join, "threshold": threshold, **_summary(results)}
                        )  # fmt: skip
        del detector
        gc.collect()
    rules = evaluate(documents, lambda doc: d.Rules().find(doc.text, doc.language))
    chosen = {
        name: min(
            (row for row in rows if row["detector"] == name),
            key=lambda row: row["cost"],
        )
        for name in [*d.MODELS, "hybrid"]
    }
    best_hybrids = {
        name: min(
            (r for r in rows if r["detector"] == "hybrid" and r["model"] == name),
            key=lambda row: row["cost"],
        )
        for name in d.MODELS
    }
    report = {
        "documents": len(documents),
        "settings_tried": len(rows),
        "rules": _summary(rules),
        "chosen": chosen,
        "best_hybrid_per_model": best_hybrids,
    }
    _write("tuning.json", report)
    for name, row in {
        **chosen,
        **{f"hybrid/{k}": v for k, v in best_hybrids.items()},
    }.items():
        print(name, row)


def predict() -> None:
    """Every model on the held-out part, once with its own settings and once for the hybrid."""
    import torch

    torch.set_num_threads(THREADS)
    documents = list(corpus("test"))
    pages = sum(document.pages for document in documents)
    tuning = json.loads((RESULTS / "tuning.json").read_text("utf-8"))
    runs: dict[str, Any] = {}
    for name, detector_class in d.MODELS.items():
        detector = detector_class()
        for run, setting in (
            (name, tuning["chosen"][name]),
            (f"hybrid/{name}", tuning["best_hybrid_per_model"][name]),
        ):
            detector.labels = label_sets(name)[setting["labels"]]
            texts = [
                doc.text.replace("\n", " ") if setting["join_lines"] else doc.text
                for doc in documents
            ]
            detector.candidates(texts[0], documents[0].language)  # warm up
            started = time.perf_counter()
            found = [
                detector.candidates(text, document.language)
                for text, document in zip(texts, documents, strict=True)
            ]
            seconds = (time.perf_counter() - started) / pages
            runs[run] = {
                "model": name,
                "threshold": setting["threshold"],
                "seconds_per_page": round(seconds, 4),
                "spans": {
                    document.name: [
                        [
                            span.start,
                            span.end,
                            KINDS.index(span.kind),
                            round(span.score, 3),
                        ]
                        for span in sorted(spans)
                        if span.score >= min(THRESHOLDS)
                    ]
                    for document, spans in zip(documents, found, strict=True)
                },
            }
            print(run, f"{seconds:.3f} s per page", flush=True)
        del detector
        gc.collect()
    fingerprints = {document.name: fingerprint(document) for document in documents}
    _write(
        "predictions.json",
        {"kinds": KINDS, "texts": fingerprints, "runs": runs},
        compact=True,
    )


def fingerprint(document: Document) -> str:
    return hashlib.sha256(document.text.encode()).hexdigest()[:16]


class Replay(d.Detector):
    """A model whose candidates were saved earlier."""

    name = "replay"

    def __init__(self, run: Mapping[str, Any], threshold: float | None = None) -> None:
        self.model = d.MODELS[run["model"]]
        self.threshold = run["threshold"] if threshold is None else threshold
        self.saved = {
            name: [Span(start, end, KINDS[kind], score) for start, end, kind, score in spans]
            for name, spans in run["spans"].items()
        }

    def candidates(self, text: str, language: str) -> list[Span]:
        raise NotImplementedError

    def assemble(self, text: str, candidates: Sequence[Span], language: str) -> list[Span]:
        # Models differ in how they join candidates, so borrow the method of the class.
        return self.model.assemble(self, text, candidates, language)

    def of(self, document: Document) -> list[Span]:
        return self.assemble(document.text, self.saved[document.name], document.language)


def _measures(
    results: Sequence[m.DocumentResult],
    samples: NDArray[np.int64],
    seconds: float | None = None,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "items_leaked": m.leak_rate(results),
        "items_leaked_interval": m.interval(m.leak_samples(results, samples)),
        "items_missed_completely": m.missed_rate(results),
        "characters_leaked": m.character_leak_rate(results),
        "ordinary_hidden": m.over_redaction(results),
        "ordinary_hidden_interval": m.interval(m.over_redaction_samples(results, samples)),
        "traps_hit": m.trap_rate(results),
        "precision": m.precision(results),
        "right_type": m.type_accuracy(results),
        "by_kind": {kind: m.leak_rate(results, kind) for kind in Kind},
        "by_language": {
            language: {
                "items_leaked": m.leak_rate([r for r in results if r.language == language]),
                "ordinary_hidden": m.over_redaction([r for r in results if r.language == language]),
            }
            for language in ("en", "pl")
        },
        "by_template": {
            template: m.leak_rate([r for r in results if r.template == template])
            for template in sorted({r.template for r in results})
        },
    }
    if seconds is not None:
        row["seconds_per_page"] = seconds
    return row


def never_in_full(document: Document, result: m.DocumentResult) -> int:
    """How many leaked names belong to people whose full name is nowhere in the document."""
    names = [
        (document.text[span.start : span.end], item.leaked)
        for span, item in zip(document.truth, result.items, strict=True)
        if span.kind is Kind.PERSON
    ]
    full = [name for name, _ in names if len(parts(name)) > 1]
    return sum(
        leaked and not any(same_person(name, other, document.language) for other in full)
        for name, leaked in names
    )


def measure() -> dict[str, Any]:
    """Everything the README quotes about the detectors, from the committed predictions."""
    documents = list(corpus("test"))
    saved = json.loads((RESULTS / "predictions.json").read_text("utf-8"))
    for document in documents:
        if saved["texts"][document.name] != fingerprint(document):
            raise SystemExit(f"{document.name} changed. Run `predict` again.")
    runs = saved["runs"]
    tuning = json.loads((RESULTS / "tuning.json").read_text("utf-8"))
    winner = tuning["chosen"]["hybrid"]["model"]

    rules = evaluate(documents, lambda doc: d.Rules().find(doc.text, doc.language))
    results = {"rules": rules}
    results |= {name: evaluate(documents, Replay(runs[name]).of) for name in d.MODELS}
    hybrids = {
        name: evaluate(documents, partial(_hybrid, Replay(runs[f"hybrid/{name}"])))
        for name in d.MODELS
    }
    results["hybrid"] = hybrids[winner]
    results["hybrid-gliner2"] = hybrids["gliner2"]
    samples = m.resample(rules, SAMPLES)

    alone = Replay(runs[f"hybrid/{winner}"])

    def with_rules(document: Document) -> list[Span]:
        return d.with_rules(document.text, alone.of(document))

    def with_repeated_values(document: Document) -> list[Span]:
        return with_repeats(document.text, with_rules(document))

    layers = {
        "model alone": evaluate(documents, alone.of),
        "+ rules with checksums": evaluate(documents, with_rules),
        "+ repeated values": evaluate(documents, with_repeated_values),
        "+ parts of full names": results["hybrid"],
    }
    curves: dict[str, list[dict[str, float]]] = {}
    sources = {name: name for name in d.MODELS}
    sources |= {"hybrid": f"hybrid/{winner}", "hybrid-gliner2": "hybrid/gliner2"}
    for name, source in sources.items():
        curves[name] = []
        for threshold in THRESHOLDS:
            replay = Replay(runs[source], threshold)
            find = replay.of if name in d.MODELS else partial(_hybrid, replay)
            point = evaluate(documents, find)
            curves[name].append(
                {
                    "threshold": threshold,
                    "items_leaked": m.leak_rate(point),
                    "ordinary_hidden": m.over_redaction(point),
                }
            )
    seconds = {name: runs[source]["seconds_per_page"] for name, source in sources.items()}
    base = m.leak_samples(results["hybrid"], samples)
    truth = [span.kind for document in documents for span in document.truth]
    report = {
        "corpus": {
            "documents": len(documents),
            "pages": sum(document.pages for document in documents),
            "items": len(truth),
            "items_by_kind": {kind: truth.count(kind) for kind in Kind},
            "traps": sum(len(document.marked(TRAP)) for document in documents),
        },
        "detectors": {
            name: _measures(result, samples, seconds.get(name)) for name, result in results.items()
        },
        "more_leaked_than_the_hybrid": {
            name: {
                "difference": m.leak_rate(result) - m.leak_rate(results["hybrid"]),
                "interval": m.interval(m.leak_samples(result, samples) - base),
            }
            for name, result in results.items()
            if name != "hybrid"
        },
        "leaks_of_the_hybrid": {
            "items": sum(i.leaked for result in results["hybrid"] for i in result.items),
            "never_in_full": sum(map(never_in_full, documents, results["hybrid"])),
        },
        "hybrid_per_model": {name: _measures(result, samples) for name, result in hybrids.items()},
        "layers": {name: _measures(result, samples) for name, result in layers.items()},
        "curves": curves,
    }
    rounded: dict[str, Any] = _rounded(report)
    return rounded


def score() -> None:
    _write("benchmark.json", measure())


def _hybrid(model: Replay, document: Document) -> list[Span]:
    return d.Hybrid(model).assemble(document.text, model.saved[document.name], document.language)


def _rounded(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, dict):
        return {key: _rounded(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_rounded(item) for item in value]
    return value


def _write(name: str, content: Any, compact: bool = False) -> None:
    text = json.dumps(content, ensure_ascii=False, indent=None if compact else 1)
    (RESULTS / name).write_text(text + "\n", "utf-8")
    print(f"Wrote results/{name}")


if __name__ == "__main__":
    {"tune": tune, "predict": predict, "score": score}[sys.argv[1]]()
