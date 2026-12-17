"""Tests for :mod:`markdown_to_pdf.compare`."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from markdown_to_pdf import compare
from markdown_to_pdf.compare import (
    CompareSettings,
    TableShape,
    compare_pair,
    compare_tables,
    extract_words,
    hash_label,
    markdown_tables,
    merge_continued_tables,
    normalize_lines,
    strip_markdown,
)

# ── Normalisation ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("markdown", "expected"),
    [
        ("# Heading", "heading"),
        ("**bold** and *italic*", "bold and italic"),
        ("Use `pip install` now", "use pip install now"),
        ("A [link](https://x.org) here", "a link here"),
        ("![alt text](img.png) caption", "caption"),
        ("- [x] finished task", "finished task"),
        ("1. first item", "first item"),
        ("| cell one | cell two |", "cell one cell two"),
        ("Text with note[^1]", "text with note"),
        ("<b>raw html</b>", "raw html"),
        ("snake_case_name", "snake case name"),
    ],
)
def test_strip_and_normalize(markdown: str, expected: str) -> None:
    assert normalize_lines(strip_markdown(markdown)) == [expected]


def test_structural_lines_are_removed() -> None:
    markdown = (
        "---\ntitle: secret\n---\n"
        "```python\nprint('kept')\n```\n"
        ":::landscape\ncontent\n:::\n"
        "|---|:---:|\n"
    )
    assert normalize_lines(strip_markdown(markdown)) == [
        "print('kept')",
        "content",
    ]


def test_short_lines_and_footers_are_dropped() -> None:
    assert normalize_lines("abc\nPage 3 of 10\nlong enough") == ["long enough"]


def test_extract_words_is_unicode_aware() -> None:
    assert extract_words("Ação rápida: naïve café_bar a1b2") == [
        "ação",
        "rápida",
        "naïve",
        "café",
        "a1b2",
    ]


def test_hash_label_is_stable_and_normalised() -> None:
    assert hash_label("  Total  Amount ") == hash_label("total amount")
    assert hash_label("total") != hash_label("amount")
    assert len(hash_label("x")) == 8


# ── Tables ───────────────────────────────────────────────────────────


def test_markdown_tables_use_the_real_parser() -> None:
    markdown = (
        "| **Name** | `Age` |\n|---|---|\n| a | 1 |\n\n"
        "No | Leading | Pipes\n---|---|---\n1 | 2 | 3\n\n"
        "```\n| fake | table |\n|---|---|\n```\n"
    )
    tables = markdown_tables(markdown)
    assert [t.columns for t in tables] == [2, 3]
    # Formatting markers are ignored, like in the rendered PDF.
    assert tables[0].header_hashes == (hash_label("Name"), hash_label("Age"))


def _shape(columns: int, labels: str, page: int = -1) -> TableShape:
    hashes = tuple(hash_label(label) for label in labels.split())
    return TableShape(columns, hashes, page)


def test_compare_tables_identical() -> None:
    tables = [_shape(2, "a b")]
    assert compare_tables(tables, tables) == ("1/1", [])


def test_compare_tables_none() -> None:
    assert compare_tables([], []) == ("none", [])


def test_compare_tables_count_mismatch() -> None:
    summary, problems = compare_tables([_shape(2, "a b")] * 2, [])
    assert summary == "0/2"
    assert problems == ["table count differs: md=2 pdf=0"]


def test_compare_tables_column_mismatch() -> None:
    _, problems = compare_tables([_shape(3, "a b c")], [_shape(2, "a b")])
    assert problems == ["table 1: 3 columns in md, 2 in pdf"]


def test_compare_tables_reordered_columns() -> None:
    _, problems = compare_tables([_shape(2, "a b")], [_shape(2, "b a")])
    assert problems == ["table 1: columns in the wrong order"]


def test_compare_tables_changed_headers() -> None:
    _, problems = compare_tables([_shape(2, "a b")], [_shape(2, "a z")])
    assert problems == ["table 1: header contents changed"]


def test_tables_split_over_pages_are_merged() -> None:
    tables = [
        _shape(2, "a b", page=0),
        _shape(2, "a b", page=1),  # continuation (repeated header)
        _shape(2, "a b", page=2),  # continuation
        _shape(2, "a b", page=4),  # gap: a different table
        _shape(3, "x y z", page=5),
    ]
    merged = merge_continued_tables(tables)
    assert [(t.columns, t.page) for t in merged] == [(2, 2), (2, 4), (3, 5)]


# ── compare_pair (PDFs built with PyMuPDF) ───────────────────────────

_DOC = """# Annual Report

The committee approved the budget for the next fiscal year.
Revenue grew steadily across every regional office.
Operating expenses decreased after the migration finished.
"""


def test_matching_pdf_has_no_problems(
    tmp_path: Path,
    write_file: Callable[..., Path],
    make_pdf: Callable[..., Path],
) -> None:
    markdown = write_file("doc.md", _DOC)
    lines = normalize_lines(strip_markdown(_DOC))
    pdf = make_pdf(tmp_path / "doc.pdf", [[*lines, "Page 1 of 1"]])
    result = compare_pair(markdown, pdf)
    assert result.ok, result.problems
    assert result.analysed
    assert result.line_similarity == pytest.approx(1.0)
    assert result.coverage == pytest.approx(1.0)
    expected = "none" if compare.table_detection_supported() else "n/a"
    assert result.tables_summary == expected


def test_truncated_pdf_is_flagged(
    tmp_path: Path,
    write_file: Callable[..., Path],
    make_pdf: Callable[..., Path],
) -> None:
    markdown = write_file("doc.md", _DOC)
    pdf = make_pdf(tmp_path / "doc.pdf", [["Annual Report"]])
    result = compare_pair(markdown, pdf)
    assert result.coverage < 0.5
    assert any("low word coverage" in p for p in result.problems)
    assert any("low line similarity" in p for p in result.problems)


def test_reordered_text_lowers_word_similarity(
    tmp_path: Path,
    write_file: Callable[..., Path],
    make_pdf: Callable[..., Path],
) -> None:
    markdown = write_file("doc.md", _DOC)
    lines = normalize_lines(strip_markdown(_DOC))
    pdf = make_pdf(tmp_path / "doc.pdf", [list(reversed(lines))])
    settings = CompareSettings(min_word_similarity=0.9)
    result = compare_pair(markdown, pdf, settings)
    assert result.coverage == pytest.approx(1.0)  # same words...
    assert result.word_similarity < 0.9  # ...in another order
    assert any("low word similarity" in p for p in result.problems)


def test_broken_characters_are_flagged(
    tmp_path: Path,
    write_file: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Base-14 PDF fonts cannot draw U+FFFD, so the extracted content is
    # simulated instead of building a PDF that contains it.
    def _fake_analyse(pdf: Path, max_table_pages: int | None) -> object:
        return compare._PdfContent(
            lines=["broken text here"],
            words=["broken", "text", "here"],
            encoding_errors=2,
            tables=[],
            tables_detected=max_table_pages is not None,
        )

    monkeypatch.setattr(compare, "_analyse_pdf", _fake_analyse)
    markdown = write_file("doc.md", "Broken text here")
    pdf = write_file("doc.pdf", b"%PDF-1.7")
    result = compare_pair(markdown, pdf, CompareSettings(check_tables=False))
    assert result.encoding_errors == 2
    assert result.tables_summary == "skipped"
    assert result.problems == ["2 broken character(s) in the PDF"]


def test_missing_pdf(tmp_path: Path, write_file: Callable[..., Path]) -> None:
    result = compare_pair(write_file("doc.md", _DOC), tmp_path / "doc.pdf")
    assert result.problems == ["PDF not found"]
    assert not result.analysed


def test_unreadable_pdf(write_file: Callable[..., Path]) -> None:
    pytest.importorskip("pymupdf")
    pdf = write_file("doc.pdf", b"not a pdf at all")
    result = compare_pair(write_file("doc.md", _DOC), pdf)
    assert result.problems[0].startswith("cannot read the PDF")


def test_tiny_documents_are_not_flagged(
    tmp_path: Path,
    write_file: Callable[..., Path],
    make_pdf: Callable[..., Path],
) -> None:
    """Regression: no comparable lines used to mean similarity 0."""
    markdown = write_file("doc.md", "# Hi\n\nok\n")
    pdf = make_pdf(tmp_path / "doc.pdf", [["Hi", "ok"]])
    assert compare_pair(markdown, pdf).ok


def test_old_pymupdf_skips_table_checks(
    tmp_path: Path,
    write_file: Callable[..., Path],
    make_pdf: Callable[..., Path],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PyMuPDF < 2 mis-detects styled tables: report n/a, not errors."""
    pymupdf = pytest.importorskip("pymupdf")
    monkeypatch.setattr(pymupdf, "pymupdf_version_tuple", (1, 28, 2))
    assert not compare.table_detection_supported()
    markdown = write_file("doc.md", "| a | b |\n|---|---|\n| 1 | 2 |\n")
    pdf = make_pdf(tmp_path / "doc.pdf", [["a b", "1 2"]])
    result = compare_pair(markdown, pdf)
    assert result.tables_summary == "n/a"
    assert not any("table" in problem for problem in result.problems)
