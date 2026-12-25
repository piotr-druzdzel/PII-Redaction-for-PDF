"""The committed results belong to the committed code. No model is needed to check that."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

import benchmark
from pdfpii import detectors

RESULTS = Path(__file__).resolve().parents[1] / "results"


def load(name: str) -> Any:
    return json.loads((RESULTS / name).read_text("utf-8"))


@pytest.mark.parametrize("name", detectors.MODELS)
def test_every_model_uses_the_settings_chosen_on_the_tuning_part(name: str) -> None:
    chosen, model = load("tuning.json")["chosen"][name], detectors.MODELS[name]
    assert benchmark.label_sets(name)[chosen["labels"]] == model.LABELS
    assert (chosen["threshold"], chosen["join_lines"]) == (model.threshold, model.join_lines)


@pytest.mark.parametrize("name", detectors.HYBRIDS)
def test_the_hybrids_use_the_settings_chosen_on_the_tuning_part(name: str) -> None:
    model, labels, threshold = detectors.HYBRIDS[name]
    chosen = load("tuning.json")["best_hybrid_per_model"][model.name]
    assert benchmark.label_sets(model.name)[chosen["labels"]] == labels
    assert (chosen["threshold"], chosen["join_lines"]) == (threshold, model.join_lines)


def test_the_default_hybrid_won_on_the_tuning_part() -> None:
    assert load("tuning.json")["chosen"]["hybrid"]["model"] == detectors.HYBRIDS["hybrid"][0].name


def test_the_benchmark_follows_from_the_committed_predictions() -> None:
    assert json.loads(json.dumps(benchmark.measure())) == load("benchmark.json")
