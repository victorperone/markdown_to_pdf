"""Shared pytest fixtures."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from markdown_to_pdf import converter
from markdown_to_pdf.deps import weasyprint_problem

FIXTURES_DIR = Path(__file__).parent / "fixtures"

#: Fake but well-formed enough PDF payload for tests that stub out
#: WeasyPrint.
FAKE_PDF = b"%PDF-1.7\n% fake pdf written by the test suite\n%%EOF\n"

_WEASYPRINT_PROBLEM = weasyprint_problem()

requires_weasyprint = pytest.mark.skipif(
    _WEASYPRINT_PROBLEM is not None,
    reason=f"WeasyPrint unavailable: {_WEASYPRINT_PROBLEM}",
)


@pytest.fixture
def fixtures_dir() -> Path:
    """Folder with the Markdown fixtures."""
    return FIXTURES_DIR


@pytest.fixture
def write_file(tmp_path: Path) -> Callable[..., Path]:
    """Create a file below ``tmp_path`` (parents included)."""

    def _write(relative: str, content: str | bytes = "# Title\n") -> Path:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
        return path

    return _write


@pytest.fixture
def fake_weasyprint(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Replace the WeasyPrint call with a stub that writes FAKE_PDF.

    Yields:
        The HTML documents that were "rendered", for inspection.
    """
    rendered: list[str] = []

    def _fake_write(
        html: str, base_url: str, target: Path, css: Path | None
    ) -> None:
        rendered.append(html)
        target.write_bytes(FAKE_PDF)

    monkeypatch.setattr(converter, "_write_pdf", _fake_write)
    yield rendered


@pytest.fixture
def make_pdf() -> Callable[..., Path]:
    """Build small PDFs with PyMuPDF (no WeasyPrint needed).

    The returned factory takes a target path, a list of pages (each a
    list of text lines) and an optional ``landscape`` flag.
    """
    pymupdf = pytest.importorskip("pymupdf")

    def _make(
        target: Path,
        pages: list[list[str]],
        *,
        landscape: bool = False,
    ) -> Path:
        width, height = (842, 595) if landscape else (595, 842)
        with pymupdf.open() as document:
            for lines in pages:
                page = document.new_page(width=width, height=height)
                for number, line in enumerate(lines):
                    page.insert_text((72, 72 + 16 * number), line)
            target.parent.mkdir(parents=True, exist_ok=True)
            document.save(str(target))
        return target

    return _make
