.DEFAULT_GOAL := help
.PHONY: help setup models sample benchmark public score figures test lint format typecheck ci

help: ## Show this list
	@awk 'BEGIN {FS = ":.*## "} /^[a-z-]+:.*## / {printf "  %-10s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup: ## Install the locked dependencies, without the models
	uv sync --locked

models: ## Install the model libraries too (about 1 GB of spaCy pipelines; weights come later)
	uv sync --locked --extra models

sample: ## Write twelve synthetic documents to data/sample
	uv run pdfpii sample data/sample

benchmark: ## Tune, predict and score all detectors (needs `make models`, about ten minutes)
	uv run --extra models python scripts/benchmark.py tune
	uv run --extra models python scripts/benchmark.py predict
	uv run python scripts/benchmark.py score

public: ## Run all detectors on an EU law in two languages (needs `make models`)
	uv run --extra models python scripts/public_document.py

score: ## Recompute results/benchmark.json from the committed predictions
	uv run python scripts/benchmark.py score

figures: ## Draw the pictures of the README
	uv run python scripts/figures.py

test: ## Run the tests
	uv run pytest

lint: ## Lint and check the formatting
	uv run ruff check .
	uv run ruff format --check .

format: ## Fix what the linter can fix and reformat
	uv run ruff check --fix .
	uv run ruff format .

typecheck: ## Check the types
	uv run mypy

ci: lint typecheck test ## Everything the CI runs except the command-line demo
