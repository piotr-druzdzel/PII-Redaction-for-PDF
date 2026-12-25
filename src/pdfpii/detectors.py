"""Five ways to find personal data, behind one interface.

`Rules` needs nothing. The others load open models that run on this machine: they need the
`models` extra (`uv sync --extra models`) and download their weights once, at a pinned revision.
No text leaves the machine.
"""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, ClassVar

from pdfpii import checksums, rules
from pdfpii.names import other_mentions
from pdfpii.spans import Kind, Span, merge, with_repeats

# Kinds that a checksum settles. The hybrid trusts the rules alone for them.
CHECKSUMMED = frozenset({Kind.NATIONAL_ID, Kind.TAX_ID, Kind.BANK_ACCOUNT, Kind.CARD})


def kind_of_number(value: str) -> Kind:
    """The kind of an identifier for models that only say `account number` or `government id`."""
    digits = re.sub(r"\D", "", value)
    if checksums.is_pesel(digits):
        return Kind.NATIONAL_ID
    if checksums.is_nip(digits):
        return Kind.TAX_ID
    if checksums.is_card(digits):
        return Kind.CARD
    return Kind.BANK_ACCOUNT


def chunks(text: str, size: int, overlap: int) -> Iterator[tuple[int, str]]:
    """Cut a long text at line breaks into overlapping pieces with their offsets."""
    start = 0
    while True:
        if len(text) - start <= size:
            yield start, text[start:]
            return
        cut = text.rfind("\n", start + size // 2, start + size)
        end = cut + 1 if cut > 0 else start + size
        yield start, text[start:end]
        back = text.find("\n", end - overlap, end - 1)
        start = back + 1 if back > 0 else end - overlap


class Detector(ABC):
    """Finds personal data in a text. `find` applies the threshold, `candidates` does not."""

    name: ClassVar[str]
    threshold: float = 0.5
    # Whether line breaks are turned into spaces before the text is read.
    join_lines: bool = False

    @abstractmethod
    def candidates(self, text: str, language: str) -> list[Span]:
        """Everything the detector can see, with scores from 0 to 1."""

    def assemble(self, text: str, candidates: Sequence[Span], language: str) -> list[Span]:
        """Turn candidates into the final findings."""
        return merge(span for span in candidates if span.score >= self.threshold)

    def find(self, text: str, language: str) -> list[Span]:
        source = text.replace("\n", " ") if self.join_lines else text
        return self.assemble(text, self.candidates(source, language), language)


class Rules(Detector):
    """Regular expressions with checksums, see `pdfpii.rules`."""

    name = "rules"

    def candidates(self, text: str, language: str) -> list[Span]:
        return rules.find(text)


@dataclass(frozen=True)
class Weights:
    """A model on Hugging Face, pinned to one commit."""

    repository: str
    revision: str
    files: tuple[str, ...]
    folder: str = ""

    def fetch(self) -> str:
        """Download the weights, or find them in the cache, and return their folder."""
        from huggingface_hub import snapshot_download

        path = snapshot_download(
            self.repository, revision=self.revision, allow_patterns=list(self.files)
        )
        return f"{path}/{self.folder}" if self.folder else str(path)


class Model(Detector):
    """A detector with labels of its own, each of them mapped to a kind or to nothing."""

    LABELS: ClassVar[dict[str, Kind | None]]
    labels: dict[str, Kind | None]

    @abstractmethod
    def __init__(self, labels: Mapping[str, Kind | None] | None = None) -> None: ...


class Presidio(Model):
    """Presidio with the large spaCy pipelines for English and Polish.

    Presidio has no recogniser for the Polish tax number and no entity for a street address. Its
    `LOCATION` stands for addresses. `DATE_TIME` would hide every date, so it is off by default.
    """

    name = "presidio"
    threshold = 0.05
    join_lines = True
    LABELS: ClassVar[dict[str, Kind | None]] = {
        "PERSON": Kind.PERSON,
        "LOCATION": Kind.ADDRESS,
        "EMAIL_ADDRESS": Kind.EMAIL,
        "PHONE_NUMBER": Kind.PHONE,
        "PL_PESEL": Kind.NATIONAL_ID,
        "IBAN_CODE": Kind.BANK_ACCOUNT,
        "CREDIT_CARD": Kind.CARD,
    }

    def __init__(self, labels: Mapping[str, Kind | None] | None = None) -> None:
        from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
        from presidio_analyzer.nlp_engine import NerModelConfiguration, SpacyNlpEngine
        from presidio_analyzer.predefined_recognizers import (
            CreditCardRecognizer,
            DateRecognizer,
            EmailRecognizer,
            IbanRecognizer,
            PhoneRecognizer,
            PlPeselRecognizer,
            SpacyRecognizer,
        )

        engine = SpacyNlpEngine(
            models=[
                {"lang_code": "en", "model_name": "en_core_web_lg"},
                {"lang_code": "pl", "model_name": "pl_core_news_lg"},
            ],
            ner_model_configuration=NerModelConfiguration(
                model_to_presidio_entity_mapping={
                    "PERSON": "PERSON", "persName": "PERSON",
                    "GPE": "LOCATION", "LOC": "LOCATION", "FAC": "LOCATION",
                    "placeName": "LOCATION", "geogName": "LOCATION",
                    "DATE": "DATE_TIME", "date": "DATE_TIME",
                },
                labels_to_ignore=[
                    "ORG", "orgName", "CARDINAL", "ORDINAL", "MONEY", "PERCENT", "QUANTITY", "TIME",
                    "time", "NORP", "PRODUCT", "EVENT", "WORK_OF_ART", "LAW", "LANGUAGE",
                ],
            ),
        )  # fmt: skip
        engine.load()
        registry = RecognizerRegistry(supported_languages=["en", "pl"])
        for language in ("en", "pl"):
            for recogniser in (
                CreditCardRecognizer, DateRecognizer, EmailRecognizer, IbanRecognizer,
                PlPeselRecognizer, SpacyRecognizer,
            ):  # fmt: skip
                registry.add_recognizer(recogniser(supported_language=language))
            # Leniency 0 also accepts numbers from ranges that are reserved for fiction.
            registry.add_recognizer(
                PhoneRecognizer(
                    supported_language=language,
                    supported_regions=("GB", "PL"),
                    leniency=0,
                )
            )
        self.engine = AnalyzerEngine(
            registry=registry, nlp_engine=engine, supported_languages=["en", "pl"]
        )
        self.labels = dict(labels or self.LABELS)

    def candidates(self, text: str, language: str) -> list[Span]:
        wanted = {label: kind for label, kind in self.labels.items() if kind is not None}
        results = self.engine.analyze(text, language=language, entities=list(wanted))
        return [
            Span(r.start, r.end, wanted[r.entity_type], r.score)
            for r in results
            if r.entity_type != "PHONE_NUMBER" or _dialable(text[r.start : r.end])
        ]


def _dialable(number: str) -> bool:
    """Presidio's default strictness, except that numbers reserved for fiction are welcome too.

    Without the exception, the invented phone numbers of the benchmark could not be found.
    """
    import phonenumbers

    for region in ("GB", "PL"):
        try:
            parsed = phonenumbers.parse(number, region)
        except phonenumbers.NumberParseException:
            continue
        national = str(parsed.national_number)
        fictional = (parsed.country_code == 48 and national.startswith("99")) or (
            parsed.country_code == 44 and national.startswith("7700900")
        )
        if phonenumbers.is_valid_number(parsed) or (fictional and len(national) in (9, 10)):
            return True
    return False


class Gliner(Model):
    """GLiNER multi PII by Urchade Zaratiana: any label in plain words, six languages, no Polish."""

    name = "gliner"
    threshold = 0.05
    WEIGHTS = Weights(
        "urchade/gliner_multi_pii-v1",
        "1fcf13e85f4eef5394e1fcd406cf2ca9ea82351d",
        ("*.json", "*.bin"),
    )
    # The configuration and the tokenizer of the encoder live in a repository of their own.
    ENCODER = Weights(
        "microsoft/mdeberta-v3-base",
        "a0484667b22365f84929a935b5e50a51f71f159d",
        ("*.json", "spm.model"),
    )
    CORE: ClassVar[dict[str, Kind | None]] = {
        "person": Kind.PERSON,
        "address": Kind.ADDRESS,
        "postal code": Kind.ADDRESS,
        "email address": Kind.EMAIL,
        "phone number": Kind.PHONE,
        "date of birth": Kind.BIRTH_DATE,
        "national id number": Kind.NATIONAL_ID,
        "tax identification number": Kind.TAX_ID,
        "iban": Kind.BANK_ACCOUNT,
        "credit card number": Kind.CARD,
    }
    LABELS: ClassVar[dict[str, Kind | None]] = {
        **CORE,
        "first name": Kind.PERSON,
        "last name": Kind.PERSON,
        "city": Kind.ADDRESS,
        "organization": None,
    }

    def __init__(self, labels: Mapping[str, Kind | None] | None = None) -> None:
        from gliner import GLiNER

        self.labels = dict(labels or self.LABELS)
        weights, encoder = Path(self.WEIGHTS.fetch()), Path(self.ENCODER.fetch())
        # GLiNER would look the encoder up by name, at its latest version. Pin that one too.
        with TemporaryDirectory() as folder:
            config = json.loads((weights / "gliner_config.json").read_text("utf-8"))
            config["model_name"] = str(encoder)
            (Path(folder) / "gliner_config.json").write_text(json.dumps(config), "utf-8")
            (Path(folder) / "pytorch_model.bin").symlink_to(weights / "pytorch_model.bin")
            self.model: Any = GLiNER.from_pretrained(folder, local_files_only=True)
        self.model.eval()

    def candidates(self, text: str, language: str) -> list[Span]:
        spans = []
        for offset, part in chunks(text, 1200, 200):
            for found in self.model.predict_entities(part, list(self.labels), threshold=0.05):
                kind = self.labels[found["label"]]
                if kind is not None:
                    start, end = offset + found["start"], offset + found["end"]
                    spans.append(Span(start, end, kind, round(float(found["score"]), 4)))
        return spans


class Gliner2(Model):
    """GLiNER2-PII by Fastino: 42 labels, seven languages, no Polish."""

    name = "gliner2"
    threshold = 0.3
    WEIGHTS = Weights(
        "fastino/gliner2-privacy-filter-PII-multi",
        "bb79244e189b0b5ae62b0abe00922b5931800864",
        ("*.json", "*.safetensors"),
    )
    # A span has at most eight words, so an address also needs the labels of its parts.
    CORE: ClassVar[dict[str, Kind | None]] = {
        "person": Kind.PERSON,
        "address": Kind.ADDRESS,
        "street_address": Kind.ADDRESS,
        "postal_code": Kind.ADDRESS,
        "email": Kind.EMAIL,
        "phone_number": Kind.PHONE,
        "date_of_birth": Kind.BIRTH_DATE,
        "national_id_number": Kind.NATIONAL_ID,
        "tax_id": Kind.TAX_ID,
        "iban": Kind.BANK_ACCOUNT,
        "card_number": Kind.CARD,
    }
    LABELS: ClassVar[dict[str, Kind | None]] = {
        **CORE,
        "first_name": Kind.PERSON,
        "last_name": Kind.PERSON,
        "city": Kind.ADDRESS,
        "organization": None,
    }

    def __init__(self, labels: Mapping[str, Kind | None] | None = None) -> None:
        from gliner2 import GLiNER2

        self.labels = dict(labels or self.LABELS)
        self.model: Any = GLiNER2.from_pretrained(self.WEIGHTS.fetch())
        self.model.eval()

    def candidates(self, text: str, language: str) -> list[Span]:
        spans = []
        for offset, part in chunks(text, 1200, 200):
            found = self.model.extract_entities(
                part,
                list(self.labels),
                threshold=0.05,
                include_confidence=True,
                include_spans=True,
            )
            for label, entities in found["entities"].items():
                kind = self.labels[label]
                if kind is None:
                    continue
                for entity in entities:
                    start, end = offset + entity["start"], offset + entity["end"]
                    spans.append(Span(start, end, kind, round(float(entity["confidence"]), 4)))
        return spans


class DeTars(Gliner2):
    """DeTars-PII, a GLiNER2-PII adapted to 27 languages, Polish among them.

    This is the multilingual GLiNER2 checkpoint, not the vendor's own runtime around it.
    """

    name = "detars"
    threshold = 0.4
    WEIGHTS = Weights(
        "DeTars/DeTars-PII",
        "26496c8f4547bf168d0b37d8ce23503168092f99",
        ("gliner2/multilingual/*",),
        "gliner2/multilingual",
    )
    CORE: ClassVar[dict[str, Kind | None]] = {
        "person": Kind.PERSON,
        "email": Kind.EMAIL,
        "phone_number": Kind.PHONE,
        "address": Kind.ADDRESS,
        "government_id": Kind.NATIONAL_ID,
        "bank_account": Kind.BANK_ACCOUNT,
        "card_number": Kind.CARD,
        "date_of_birth": Kind.BIRTH_DATE,
        "tax_id": Kind.TAX_ID,
    }
    LABELS: ClassVar[dict[str, Kind | None]] = {
        **CORE,
        "first_name": Kind.PERSON,
        "last_name": Kind.PERSON,
        "city": Kind.ADDRESS,
    }


class PrivacyFilter(Model):
    """OpenAI Privacy Filter: a token classifier with eight fixed labels, primarily English.

    `private_date` marks most dates, not only dates of birth, so it is off by default.

    The score of a token is the probability that it belongs to any private label. Neighbouring
    tokens with the same label form a span.
    """

    name = "privacy-filter"
    threshold = 0.05
    WEIGHTS = Weights(
        "openai/privacy-filter",
        "7ffa9a043d54d1be65afb281eddf0ffbe629385b",
        ("config.json", "model.safetensors", "tokenizer*.json"),
    )
    LABELS: ClassVar[dict[str, Kind | None]] = {
        "private_person": Kind.PERSON,
        "private_address": Kind.ADDRESS,
        "private_email": Kind.EMAIL,
        "private_phone": Kind.PHONE,
        "private_date": None,
        "account_number": Kind.BANK_ACCOUNT,
        "secret": Kind.BANK_ACCOUNT,
        "private_url": None,
    }

    def __init__(self, labels: Mapping[str, Kind | None] | None = None) -> None:
        import torch
        from transformers import AutoModelForTokenClassification, AutoTokenizer

        self.labels = dict(labels or self.LABELS)
        folder = self.WEIGHTS.fetch()
        self.tokenizer: Any = AutoTokenizer.from_pretrained(folder)
        self.model: Any = AutoModelForTokenClassification.from_pretrained(folder, dtype="float32")
        self.model.eval()
        self.torch = torch
        names = self.model.config.id2label
        self.outside = next(i for i, name in names.items() if name == "O")
        self.columns = {
            label: [i for i, name in names.items() if name.endswith(f"-{label}")]
            for label in self.LABELS
        }

    def candidates(self, text: str, language: str) -> list[Span]:
        """One span per token, so that a threshold can be applied before joining them."""
        spans = []
        for offset, part in chunks(text, 8000, 400):
            encoded = self.tokenizer(part, return_tensors="pt", return_offsets_mapping=True)
            offsets = encoded.pop("offset_mapping")[0].tolist()
            with self.torch.inference_mode():
                chances = self.model(**encoded).logits[0].float().softmax(-1)
            scores = (1 - chances[:, self.outside]).tolist()
            labels = list(self.columns)
            sums = self.torch.stack([chances[:, self.columns[x]].sum(-1) for x in labels])
            best = sums.argmax(0).tolist()
            for (start, end), score, index in zip(offsets, scores, best, strict=True):
                while start < end and part[start].isspace():
                    start += 1
                kind = self.labels[labels[index]]
                if score >= 0.01 and kind is not None and start < end:
                    spans.append(Span(offset + start, offset + end, kind, round(score, 4)))
        return spans

    def assemble(self, text: str, candidates: Sequence[Span], language: str) -> list[Span]:
        return join_tokens(text, [span for span in candidates if span.score >= self.threshold])


def join_tokens(text: str, tokens: Sequence[Span]) -> list[Span]:
    """Join neighbouring tokens of one kind and name the numbers among them."""
    joined: list[Span] = []
    for token in sorted(set(tokens)):
        if joined and joined[-1].kind == token.kind:
            last = joined[-1]
            if not text[last.end : token.start].strip(" \n"):
                end, score = max(last.end, token.end), max(last.score, token.score)
                joined[-1] = replace(last, end=end, score=score)
                continue
        joined.append(token)
    return merge(
        replace(span, kind=kind_of_number(text[span.start : span.end]))
        if span.kind is Kind.BANK_ACCOUNT
        else span
        for span in joined
    )


class Hybrid(Detector):
    """Rules for everything with a checksum or a fixed form, a model for the rest.

    What the model says about checksummed numbers is ignored. In the end every value that was
    found once is hidden wherever else it occurs, and so is every part of a full name.
    """

    name = "hybrid"

    def __init__(self, model: Detector) -> None:
        self.model = model
        self.join_lines = model.join_lines

    def candidates(self, text: str, language: str) -> list[Span]:
        return self.model.candidates(text, language)

    def assemble(self, text: str, candidates: Sequence[Span], language: str) -> list[Span]:
        spans = with_rules(text, self.model.assemble(text, candidates, language))
        spans = merge(spans + other_mentions(text, spans, language))
        return with_repeats(text, spans)


def with_rules(text: str, found: Sequence[Span]) -> list[Span]:
    """Merge the findings of a model with the rules."""
    from_model = [span for span in found if span.kind not in CHECKSUMMED]
    from_rules = [replace(span, score=1.0) for span in rules.find(text)]
    return merge(from_model + from_rules)


MODELS: dict[str, type[Model]] = {
    detector.name: detector for detector in (Presidio, Gliner, Gliner2, PrivacyFilter, DeTars)
}


# The models behind the hybrids, with the labels and the threshold chosen on the tuning part.
HYBRIDS: dict[str, tuple[type[Model], dict[str, Kind | None], float]] = {
    "hybrid": (Gliner, Gliner.CORE, 0.5),
    "hybrid-gliner2": (Gliner2, {**Gliner2.CORE, "city": Kind.ADDRESS}, 0.4),
}
NAMES = [Rules.name, *MODELS, *HYBRIDS]


def load(name: str) -> Detector:
    """A detector by its name, see `NAMES`. Models are downloaded on first use."""
    if name == Rules.name:
        return Rules()
    if name in HYBRIDS:
        model_class, labels, threshold = HYBRIDS[name]
        model = model_class(labels)
        model.threshold = threshold
        return Hybrid(model)
    return MODELS[name]()
