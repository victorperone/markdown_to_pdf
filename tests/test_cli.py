"""Tests for the ``md2pdf`` command line interface."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from markdown_to_pdf import __version__, cli, converter
from markdown_to_pdf.cli import (
    EXIT_ENVIRONMENT,
    EXIT_FAILURE,
    EXIT_OK,
    EXIT_USAGE,
    main,
)
from tests.conftest import FAKE_PDF


@pytest.fixture
def weasyprint_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip the WeasyPrint environment check."""
    monkeypatch.setattr(cli, "weasyprint_problem", lambda: None)


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A fake project whose input/ and output/ are the defaults."""
    (tmp_path / "input").mkdir()
    monkeypatch.setattr(cli, "default_input_dir", lambda: tmp_path / "input")
    monkeypatch.setattr(cli, "default_output_dir", lambda: tmp_path / "output")
    return tmp_path


# ── General ──────────────────────────────────────────────────────────


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_a_command_is_required() -> None:
    with pytest.raises(SystemExit) as exit_info:
        main([])
    assert exit_info.value.code == EXIT_USAGE


def test_module_entry_point_exists() -> None:
    import markdown_to_pdf.__main__  # noqa: F401


# ── convert ──────────────────────────────────────────────────────────


@pytest.mark.usefixtures("fake_weasyprint", "weasyprint_ok")
def test_convert_uses_input_and_output_by_default(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "input" / "notes.md").write_text("# Notes")
    assert main(["convert"]) == EXIT_OK
    assert (project / "output" / "notes.pdf").read_bytes() == FAKE_PDF
    out = capsys.readouterr().out
    assert "OK    notes.pdf" in out
    assert "Converted : 1" in out


@pytest.mark.usefixtures("fake_weasyprint", "weasyprint_ok")
def test_convert_skips_up_to_date_files(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "input" / "notes.md").write_text("# Notes")
    main(["convert"])
    capsys.readouterr()
    assert main(["convert"]) == EXIT_OK
    assert "SKIP  notes.pdf" in capsys.readouterr().out


@pytest.mark.usefixtures("fake_weasyprint", "weasyprint_ok")
def test_convert_recursive_mirrors_folders(
    project: Path, write_file: Callable[..., Path]
) -> None:
    write_file("input/a/b/deep.md")
    assert main(["convert", "-r"]) == EXIT_OK
    assert (project / "output" / "a" / "b" / "deep.pdf").is_file()


@pytest.mark.usefixtures("fake_weasyprint", "weasyprint_ok")
def test_convert_single_file_to_custom_output(
    tmp_path: Path, write_file: Callable[..., Path]
) -> None:
    source = write_file("docs/one.md")
    out = tmp_path / "pdfs"
    assert main(["convert", str(source), "-o", str(out)]) == EXIT_OK
    assert (out / "one.pdf").is_file()


@pytest.mark.usefixtures("weasyprint_ok")
def test_convert_reports_failures(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def _crash(*_args: object) -> None:
        raise RuntimeError("render failure")

    monkeypatch.setattr(converter, "_write_pdf", _crash)
    (project / "input" / "sub").mkdir()
    (project / "input" / "sub" / "bad.md").write_text("# Bad")
    assert main(["convert", "-r"]) == EXIT_FAILURE
    assert "FAIL  sub/bad.md: cannot render the PDF" in capsys.readouterr().out


def test_convert_empty_input(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["convert"]) == EXIT_OK
    assert "No Markdown files found" in capsys.readouterr().out


def test_convert_missing_input_has_a_hint(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "input").rmdir()
    assert main(["convert"]) == EXIT_USAGE
    assert "put your Markdown files in input/" in capsys.readouterr().err


def test_convert_missing_stylesheet(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["convert", "--css", "nope.css"]) == EXIT_USAGE
    assert "stylesheet not found" in capsys.readouterr().err


def test_convert_negative_jobs(project: Path) -> None:
    assert main(["convert", "--jobs", "-1"]) == EXIT_USAGE


@pytest.mark.usefixtures("weasyprint_ok")
def test_convert_detects_name_collisions(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "input" / "Report.md").write_text("a")
    (project / "input" / "report.markdown").write_text("b")
    assert main(["convert"]) == EXIT_FAILURE
    assert "overwrite each other" in capsys.readouterr().out


def test_convert_reports_broken_environment(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cli, "weasyprint_problem", lambda: "no pango")
    (project / "input" / "doc.md").write_text("# Doc")
    assert main(["convert"]) == EXIT_ENVIRONMENT
    assert "no pango" in capsys.readouterr().err


# ── verify / compare ─────────────────────────────────────────────────


def test_verify_requires_the_pdf_folder(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["verify"]) == EXIT_USAGE
    assert "folder not found" in capsys.readouterr().err


def test_verify_reports_missing_pymupdf(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from markdown_to_pdf.deps import MissingDependencyError

    def _missing() -> None:
        raise MissingDependencyError("PyMuPDF is required")

    monkeypatch.setattr(cli, "import_pymupdf", _missing)
    (project / "output").mkdir()
    assert main(["verify"]) == EXIT_ENVIRONMENT
    assert "PyMuPDF is required" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["verify", "compare"])
def test_quality_commands_end_to_end(
    command: str,
    project: Path,
    make_pdf: Callable[..., Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    text = "Quarterly revenue grew across every region."
    (project / "input" / "good.md").write_text(text)
    (project / "input" / "lost.md").write_text(text)
    make_pdf(project / "output" / "good.pdf", [[text]])

    assert main([command]) == EXIT_FAILURE
    out = capsys.readouterr().out
    assert "good.md" in out
    assert "FILES WITH PROBLEMS" in out
    assert "lost.md" in out.split("FILES WITH PROBLEMS")[1]
    # Privacy: the document text is never printed.
    assert text not in out


@pytest.mark.parametrize("command", ["verify", "compare"])
def test_quality_commands_success(
    command: str,
    project: Path,
    make_pdf: Callable[..., Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    text = "Quarterly revenue grew across every region."
    (project / "input" / "good.md").write_text(text)
    make_pdf(project / "output" / "good.pdf", [[text]])
    assert main([command]) == EXIT_OK
    assert "PROBLEM" not in capsys.readouterr().out


@pytest.mark.parametrize("command", ["verify", "compare"])
def test_quality_commands_with_empty_input(
    command: str, project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pytest.importorskip("pymupdf")
    (project / "output").mkdir()
    assert main([command]) == EXIT_OK
    assert "No Markdown files found" in capsys.readouterr().out
