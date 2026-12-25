"""The command line, with the rules only: the CI downloads no model."""

from __future__ import annotations

import sys
from pathlib import Path

import pymupdf
import pytest

from pdfpii import cli, redact
from pdfpii.detectors import Rules
from pdfpii.redact import LeakError
from pdfpii.spans import Kind


@pytest.fixture
def letter(tmp_path: Path) -> Path:
    path = tmp_path / "letter.pdf"
    document = pymupdf.open()
    document.new_page().insert_text((72, 100), "Write to anna.nowak@example.org today.")
    document.save(path)
    return path


def run(*arguments: object) -> int:
    return cli.main([str(argument) for argument in arguments])


def test_find_counts_without_showing_values(
    letter: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run("find", letter, "--detector", "rules") == 0
    output = capsys.readouterr().out
    assert "EMAIL" in output
    assert "anna" not in output


def test_redact_writes_a_clean_file(letter: Path, tmp_path: Path) -> None:
    output = tmp_path / "clean.pdf"
    assert run("redact", letter, output, "--detector", "rules", "--style", "pseudonym") == 0
    with pymupdf.open(output) as document:
        text = document[0].get_text()
    assert "[EMAIL_1]" in text
    assert "anna" not in text


def test_a_type_can_be_kept(letter: Path, tmp_path: Path) -> None:
    output = tmp_path / "kept.pdf"
    assert run("redact", letter, output, "--detector", "rules", "--keep", "EMAIL") == 0
    with pymupdf.open(output) as document:
        assert "anna.nowak@example.org" in document[0].get_text()


def test_nothing_is_written_if_the_check_fails(
    letter: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(redact, "_delete", lambda page, boxes: None)
    output = tmp_path / "unsafe.pdf"
    assert run("redact", letter, output, "--detector", "rules") == 1
    assert not output.exists()
    message = capsys.readouterr().err
    assert "FAILED" in message
    assert "anna" not in message


def test_the_input_is_never_overwritten(letter: Path) -> None:
    before = letter.read_bytes()
    assert run("redact", letter, letter, "--detector", "rules") == 2
    assert letter.read_bytes() == before


def test_check_finds_text_under_boxes(letter: Path, tmp_path: Path) -> None:
    assert run("check", letter) == 0
    data = letter.read_bytes()
    document, layer = redact.open_for_reading(data)
    document.close()
    painted = tmp_path / "painted.pdf"
    painted.write_bytes(redact.draw_boxes(data, Rules().find(layer.text, "en")))
    assert run("check", painted) == 1


def test_sample_documents(tmp_path: Path) -> None:
    assert run("sample", tmp_path / "documents") == 0
    assert len(list((tmp_path / "documents").glob("*.pdf"))) == 12


def test_leaks_are_errors() -> None:
    document = pymupdf.open()
    document.new_page().insert_text((72, 100), "Anna Nowak")
    with pytest.raises(LeakError) as error:
        redact.verify(document.tobytes(), {"Anna Nowak": Kind.PERSON})
    assert "Nowak" not in str(error.value)


def test_missing_models_are_explained(
    letter: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setitem(sys.modules, "gliner", None)
    assert run("find", letter) == 2
    assert "--extra models" in capsys.readouterr().err
