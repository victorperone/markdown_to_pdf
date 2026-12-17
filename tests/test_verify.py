"""Tests for :mod:`markdown_to_pdf.verify` (PDFs built with PyMuPDF)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from markdown_to_pdf.verify import (
    MIN_AUTO_RATIO,
    automatic_threshold,
    inspect_pair,
    verify_pairs,
)

pytest.importorskip("pymupdf")

_TEXT = "The quick brown fox jumps over the lazy dog."


def test_valid_pair(
    tmp_path: Path,
    write_file: Callable[..., Path],
    make_pdf: Callable[..., Path],
) -> None:
    markdown = write_file("doc.md", _TEXT)
    pdf = make_pdf(tmp_path / "doc.pdf", [[_TEXT], [_TEXT]])
    result = inspect_pair(markdown, pdf)
    assert result.ok, result.problems
    assert result.pages == 2
    assert result.orientations == "PP"
    assert result.ratio > 1.5


def test_landscape_pages_are_reported(
    tmp_path: Path,
    write_file: Callable[..., Path],
    make_pdf: Callable[..., Path],
) -> None:
    markdown = write_file("doc.md", _TEXT)
    pdf = make_pdf(tmp_path / "doc.pdf", [[_TEXT]], landscape=True)
    assert inspect_pair(markdown, pdf).orientations == "L"


def test_missing_pdf(tmp_path: Path, write_file: Callable[..., Path]) -> None:
    result = inspect_pair(write_file("doc.md"), tmp_path / "doc.pdf")
    assert result.problems == ["PDF not generated"]
    assert not result.pdf_exists


def test_empty_pdf(write_file: Callable[..., Path]) -> None:
    result = inspect_pair(write_file("doc.md"), write_file("doc.pdf", b""))
    assert result.problems == ["PDF is empty (0 bytes)"]


def test_corrupted_pdf_signature(write_file: Callable[..., Path]) -> None:
    pdf = write_file("doc.pdf", b"<html>not a pdf</html>")
    result = inspect_pair(write_file("doc.md"), pdf)
    assert "invalid PDF signature" in result.problems[0]
    assert not result.pdf_valid


def test_unreadable_pdf_body(write_file: Callable[..., Path]) -> None:
    pdf = write_file("doc.pdf", b"%PDF-1.7\ngarbage without objects")
    result = inspect_pair(write_file("doc.md"), pdf)
    assert not result.ok


def test_pdf_without_text(
    tmp_path: Path,
    write_file: Callable[..., Path],
    make_pdf: Callable[..., Path],
) -> None:
    markdown = write_file("doc.md", _TEXT * 5)
    pdf = make_pdf(tmp_path / "doc.pdf", [[]])
    assert "no extractable text" in inspect_pair(markdown, pdf).problems[0]


def test_missing_markdown(
    tmp_path: Path, make_pdf: Callable[..., Path]
) -> None:
    pdf = make_pdf(tmp_path / "doc.pdf", [[_TEXT]])
    result = inspect_pair(tmp_path / "missing.md", pdf)
    assert result.problems == ["cannot read the Markdown file"]


# ── Thresholds ───────────────────────────────────────────────────────


def test_automatic_threshold_uses_the_median() -> None:
    assert automatic_threshold([1.0, 1.0, 0.8]) == pytest.approx(0.35)


def test_automatic_threshold_has_a_floor() -> None:
    assert automatic_threshold([0.01, 0.02]) == MIN_AUTO_RATIO
    assert automatic_threshold([]) == MIN_AUTO_RATIO


def _batch(
    tmp_path: Path,
    write_file: Callable[..., Path],
    make_pdf: Callable[..., Path],
) -> list[tuple[Path, Path]]:
    """Three healthy pairs and one PDF missing most of its text."""
    pairs = []
    for name in ("a", "b", "c"):
        markdown = write_file(f"{name}.md", _TEXT)
        pairs.append((markdown, make_pdf(tmp_path / f"{name}.pdf", [[_TEXT]])))
    truncated = write_file("truncated.md", _TEXT * 20)
    pairs.append(
        (truncated, make_pdf(tmp_path / "truncated.pdf", [["only a bit"]]))
    )
    return pairs


def test_low_ratio_is_flagged_automatically(
    tmp_path: Path,
    write_file: Callable[..., Path],
    make_pdf: Callable[..., Path],
) -> None:
    report = verify_pairs(_batch(tmp_path, write_file, make_pdf))
    assert report.automatic_threshold
    assert [r.markdown.name for r in report.failures] == ["truncated.md"]
    assert "low text ratio" in report.failures[0].problems[0]


def test_explicit_min_ratio_is_used_as_is(
    tmp_path: Path,
    write_file: Callable[..., Path],
    make_pdf: Callable[..., Path],
) -> None:
    report = verify_pairs(_batch(tmp_path, write_file, make_pdf), 0.01)
    assert not report.automatic_threshold
    assert report.threshold == 0.01
    assert report.failures == []
