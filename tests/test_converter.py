"""Tests for :mod:`markdown_to_pdf.converter`.

WeasyPrint is replaced by a stub (see the ``fake_weasyprint`` fixture)
so these tests run anywhere; real rendering is covered by
``test_integration.py``.
"""

from __future__ import annotations

import os
import stat
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from markdown_to_pdf import converter
from markdown_to_pdf.converter import (
    MAX_WORKERS,
    ConversionJob,
    ConversionOptions,
    Status,
    auto_workers,
    convert_file,
    convert_many,
    is_up_to_date,
)
from tests.conftest import FAKE_PDF


def _set_mtime(path: Path, seconds_ago: float) -> None:
    stamp = time.time() - seconds_ago
    os.utime(path, (stamp, stamp))


# ── is_up_to_date ────────────────────────────────────────────────────


class TestIsUpToDate:
    def test_missing_pdf(self, write_file: Callable[..., Path]) -> None:
        source = write_file("doc.md")
        assert not is_up_to_date(source, source.with_suffix(".pdf"))

    def test_missing_markdown(self, write_file: Callable[..., Path]) -> None:
        pdf = write_file("doc.pdf", FAKE_PDF)
        assert not is_up_to_date(pdf.with_suffix(".md"), pdf)

    def test_empty_pdf_is_stale(self, write_file: Callable[..., Path]) -> None:
        source = write_file("doc.md")
        pdf = write_file("doc.pdf", b"")
        _set_mtime(source, 10)
        assert not is_up_to_date(source, pdf)

    def test_older_pdf_is_stale(self, write_file: Callable[..., Path]) -> None:
        source = write_file("doc.md")
        pdf = write_file("doc.pdf", FAKE_PDF)
        _set_mtime(pdf, 100)
        assert not is_up_to_date(source, pdf)

    def test_same_mtime_is_up_to_date(
        self, write_file: Callable[..., Path]
    ) -> None:
        source = write_file("doc.md")
        pdf = write_file("doc.pdf", FAKE_PDF)
        stamp = time.time()
        os.utime(source, (stamp, stamp))
        os.utime(pdf, (stamp, stamp))
        assert is_up_to_date(source, pdf)

    def test_newer_pdf_is_up_to_date(
        self, write_file: Callable[..., Path]
    ) -> None:
        source = write_file("doc.md")
        pdf = write_file("doc.pdf", FAKE_PDF)
        _set_mtime(source, 100)
        assert is_up_to_date(source, pdf)


# ── convert_file ─────────────────────────────────────────────────────


@pytest.mark.usefixtures("fake_weasyprint")
class TestConvertFile:
    def test_successful_conversion(
        self, tmp_path: Path, write_file: Callable[..., Path]
    ) -> None:
        source = write_file("doc.md", "# Hello")
        target = tmp_path / "out" / "nested" / "doc.pdf"
        result = convert_file(source, target)
        assert result.status is Status.CONVERTED
        assert result.ok
        assert result.size_bytes == len(FAKE_PDF)
        assert target.read_bytes() == FAKE_PDF

    def test_pdf_permissions_follow_the_umask(
        self, tmp_path: Path, write_file: Callable[..., Path]
    ) -> None:
        """Regression: PDFs kept the 0600 mode of temporary files."""
        umask = os.umask(0o022)
        try:
            target = tmp_path / "out" / "doc.pdf"
            convert_file(write_file("doc.md"), target)
        finally:
            os.umask(umask)
        assert stat.S_IMODE(target.stat().st_mode) == 0o644

    def test_no_temporary_files_are_left(
        self, tmp_path: Path, write_file: Callable[..., Path]
    ) -> None:
        source = write_file("doc.md")
        convert_file(source, tmp_path / "out" / "doc.pdf")
        assert [p.name for p in (tmp_path / "out").iterdir()] == ["doc.pdf"]

    def test_skip_when_up_to_date(
        self, tmp_path: Path, write_file: Callable[..., Path]
    ) -> None:
        source = write_file("doc.md")
        target = write_file("out/doc.pdf", FAKE_PDF)
        _set_mtime(source, 100)
        result = convert_file(source, target)
        assert result.status is Status.SKIPPED
        assert result.ok

    def test_force_rebuilds(
        self,
        write_file: Callable[..., Path],
        fake_weasyprint: list[str],
    ) -> None:
        source = write_file("doc.md")
        target = write_file("out/doc.pdf", FAKE_PDF)
        _set_mtime(source, 100)
        result = convert_file(source, target, ConversionOptions(force=True))
        assert result.status is Status.CONVERTED
        assert len(fake_weasyprint) == 1

    def test_missing_source_reports_read_error(self, tmp_path: Path) -> None:
        source = tmp_path / "missing_file.md"
        result = convert_file(source, tmp_path / "missing_file.pdf")
        assert result.status is Status.FAILED
        assert not result.ok
        assert "cannot read file" in result.detail

    def test_non_utf8_source_is_converted_with_a_note(
        self, tmp_path: Path, write_file: Callable[..., Path]
    ) -> None:
        source = write_file("legacy.md", b"# Caf\xe9")
        result = convert_file(source, tmp_path / "legacy.pdf")
        assert result.status is Status.CONVERTED
        assert result.detail == "read as CP1252"

    def test_html_receives_the_file_name_as_title(
        self,
        tmp_path: Path,
        write_file: Callable[..., Path],
        fake_weasyprint: list[str],
    ) -> None:
        source = write_file("quarterly_report.md", "text")
        convert_file(source, tmp_path / "x.pdf")
        assert "<title>quarterly_report</title>" in fake_weasyprint[0]

    def test_empty_pdf_is_a_failure(
        self,
        tmp_path: Path,
        write_file: Callable[..., Path],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        def _empty(*_args: object) -> None:
            return None  # leaves the temporary file empty

        monkeypatch.setattr(converter, "_write_pdf", _empty)
        source = write_file("doc.md")
        target = tmp_path / "out" / "doc.pdf"
        result = convert_file(source, target)
        assert result.status is Status.FAILED
        assert "empty PDF" in result.detail
        assert list((tmp_path / "out").iterdir()) == []

    def test_renderer_crash_is_reported(
        self,
        tmp_path: Path,
        write_file: Callable[..., Path],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        def _crash(*_args: object) -> None:
            raise RuntimeError("boom")

        monkeypatch.setattr(converter, "_write_pdf", _crash)
        source = write_file("doc.md")
        result = convert_file(source, tmp_path / "out" / "doc.pdf")
        assert result.status is Status.FAILED
        assert "render the PDF" in result.detail
        assert "boom" in result.detail
        assert list((tmp_path / "out").iterdir()) == []

    def test_permission_error_on_final_write_has_a_hint(
        self,
        tmp_path: Path,
        write_file: Callable[..., Path],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        def _deny(self: Path, target: Path) -> Path:
            raise PermissionError(13, "Permission denied")

        monkeypatch.setattr(Path, "replace", _deny)
        source = write_file("doc.md")
        result = convert_file(source, tmp_path / "out" / "doc.pdf")
        assert result.status is Status.FAILED
        assert "Close the PDF" in result.detail
        assert list((tmp_path / "out").iterdir()) == []


# ── Batches ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("jobs", "cpus", "expected"),
    [
        (1, 8, 1),
        (3, 8, 1),
        (4, 8, 4),
        (4, 2, 1),
        (100, 64, MAX_WORKERS),
        (5, 6, 3),
    ],
)
def test_auto_workers(jobs: int, cpus: int, expected: int) -> None:
    assert auto_workers(jobs, cpus) == expected


@pytest.mark.usefixtures("fake_weasyprint")
def test_convert_many_sequential(
    tmp_path: Path, write_file: Callable[..., Path]
) -> None:
    jobs = [
        ConversionJob(write_file(f"{n}.md"), tmp_path / "out" / f"{n}.pdf")
        for n in "abc"
    ]
    jobs.append(ConversionJob(tmp_path / "gone.md", tmp_path / "gone.pdf"))
    results = list(convert_many(jobs, workers=1))
    statuses = [result.status for result in results]
    assert statuses == [Status.CONVERTED] * 3 + [Status.FAILED]


def test_convert_many_parallel(
    tmp_path: Path, write_file: Callable[..., Path]
) -> None:
    """Workers must report failures without real rendering."""
    jobs = [
        ConversionJob(tmp_path / f"missing{n}.md", tmp_path / f"{n}.pdf")
        for n in range(4)
    ]
    results = list(convert_many(jobs, workers=2))
    assert len(results) == 4
    assert all(r.status is Status.FAILED for r in results)
    assert {r.source for r in results} == {job.source for job in jobs}
