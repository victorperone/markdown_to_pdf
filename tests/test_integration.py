"""End-to-end tests that render real PDFs with WeasyPrint.

Skipped automatically when WeasyPrint's native libraries (Pango,
HarfBuzz...) are not available.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from markdown_to_pdf.cli import EXIT_OK, main
from markdown_to_pdf.compare import (
    compare_pair,
    table_detection_supported,
)
from markdown_to_pdf.converter import ConversionOptions, Status, convert_file
from markdown_to_pdf.verify import inspect_pair
from tests.conftest import FIXTURES_DIR, requires_weasyprint

pymupdf = pytest.importorskip("pymupdf")

pytestmark = [pytest.mark.integration, requires_weasyprint]

FIXTURE = FIXTURES_DIR / "converter_fixture.md"
SHOWCASE = Path(__file__).parents[1] / "examples" / "showcase.md"


def _orientations(pdf: Path) -> str:
    with pymupdf.open(str(pdf)) as document:
        return "".join(
            "L" if page.rect.width > page.rect.height else "P"
            for page in document
        )


def _text(pdf: Path) -> str:
    with pymupdf.open(str(pdf)) as document:
        return " ".join(page.get_text() for page in document)


@pytest.fixture(scope="module")
def fixture_pdf(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Convert the fixture once for the whole module."""
    target = tmp_path_factory.mktemp("pdf") / "converter_fixture.pdf"
    result = convert_file(FIXTURE, target, ConversionOptions(force=True))
    assert result.status is Status.CONVERTED, result.detail
    return target


@pytest.fixture(scope="module")
def showcase_pdf(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Convert the feature showcase once for the whole module."""
    target = tmp_path_factory.mktemp("pdf") / "showcase.pdf"
    result = convert_file(SHOWCASE, target, ConversionOptions(force=True))
    assert result.status is Status.CONVERTED, result.detail
    return target


def test_pdf_is_valid(fixture_pdf: Path) -> None:
    assert fixture_pdf.read_bytes().startswith(b"%PDF")


def test_wide_table_page_is_landscape_and_document_returns_to_portrait(
    fixture_pdf: Path,
) -> None:
    """Regression: content after a landscape table stayed landscape."""
    assert _orientations(fixture_pdf) == "PLP"


def test_key_text_survives(fixture_pdf: Path) -> None:
    text = _text(fixture_pdf)
    for fragment in (
        "Converter Test Report",
        "tesseract",
        "evaluated",
        "Relatório, ação, naïve, Ωmega",
    ):
        assert fragment in text


def test_quality_checks_pass_on_real_output(fixture_pdf: Path) -> None:
    assert inspect_pair(FIXTURE, fixture_pdf).ok
    comparison = compare_pair(FIXTURE, fixture_pdf)
    assert comparison.ok, comparison.problems
    expected_tables = "2/2" if table_detection_supported() else "n/a"
    assert comparison.tables_summary == expected_tables
    assert comparison.line_similarity > 0.9


def test_showcase_layout(showcase_pdf: Path) -> None:
    orientations = _orientations(showcase_pdf)
    assert orientations.startswith("P")
    assert orientations.endswith("P")
    assert orientations.count("L") == 2  # wide table + manual container


def test_showcase_metadata_comes_from_front_matter(
    showcase_pdf: Path,
) -> None:
    with pymupdf.open(str(showcase_pdf)) as document:
        metadata = document.metadata
    assert metadata["title"] == "markdown-to-pdf Feature Showcase"
    assert metadata["author"] == "Victor Perone"
    assert metadata["creator"].startswith("markdown-to-pdf")


def test_showcase_relative_image_is_embedded(showcase_pdf: Path) -> None:
    """The SVG chart's own text proves the relative path resolved."""
    assert "Pages per second by batch size" in _text(showcase_pdf)


def test_showcase_quality_checks(showcase_pdf: Path) -> None:
    assert compare_pair(SHOWCASE, showcase_pdf).ok


def test_cli_parallel_batch(tmp_path: Path) -> None:
    """Four files trigger the process pool with real rendering."""
    source = tmp_path / "in"
    source.mkdir()
    for number in range(4):
        (source / f"doc{number}.md").write_text(
            FIXTURE.read_text(encoding="utf-8"), encoding="utf-8"
        )
    output = tmp_path / "out"
    assert main(["convert", str(source), "-o", str(output)]) == EXIT_OK
    assert sorted(p.name for p in output.iterdir()) == [
        f"doc{n}.pdf" for n in range(4)
    ]
    assert main(["verify", str(source), "--pdf-dir", str(output)]) == EXIT_OK
    assert main(["compare", str(source), "--pdf-dir", str(output)]) == EXIT_OK


def test_extra_stylesheet_is_applied(tmp_path: Path) -> None:
    css = tmp_path / "landscape.css"
    css.write_text("@page { size: A4 landscape; }", encoding="utf-8")
    target = tmp_path / "custom.pdf"
    options = ConversionOptions(force=True, extra_css=css)
    assert convert_file(FIXTURE, target, options).ok
    assert set(_orientations(target)) == {"L"}
