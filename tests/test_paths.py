"""Tests for :mod:`markdown_to_pdf.paths`."""

from __future__ import annotations

from pathlib import Path

import pytest

from markdown_to_pdf import paths
from markdown_to_pdf.paths import (
    default_input_dir,
    default_output_dir,
    normalize_path,
    project_root,
    windows_to_wsl,
)


@pytest.fixture
def on_linux(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pretend to run on Linux/WSL2 regardless of the host OS."""
    monkeypatch.setattr(paths.sys, "platform", "linux")


# ── windows_to_wsl ───────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("C:\\Users\\doc.md", "/mnt/c/Users/doc.md"),
        ("C:/Users/doc.md", "/mnt/c/Users/doc.md"),
        ("d:\\data", "/mnt/d/data"),
        ("C:", "/mnt/c"),
        ("C:\\", "/mnt/c"),
    ],
)
def test_windows_to_wsl(raw: str, expected: str) -> None:
    assert windows_to_wsl(raw).as_posix() == expected


def test_windows_to_wsl_custom_mount_root() -> None:
    result = windows_to_wsl("E:\\x", mount_root=Path("/"))
    assert result.as_posix() == "/e/x"


def test_windows_to_wsl_rejects_posix_paths() -> None:
    with pytest.raises(ValueError, match="not a Windows drive path"):
        windows_to_wsl("/home/user")


# ── normalize_path ───────────────────────────────────────────────────


@pytest.mark.usefixtures("on_linux")
@pytest.mark.parametrize(
    "raw",
    [
        "C:\\Users\\doc.md",
        '"C:\\Users\\doc.md"',
        "'C:\\Users\\doc.md'",
        "  C:\\Users\\doc.md  ",
    ],
)
def test_normalize_windows_paths_on_linux(raw: str) -> None:
    assert normalize_path(raw).as_posix() == "/mnt/c/Users/doc.md"


@pytest.mark.usefixtures("on_linux")
def test_drive_letter_case_is_normalised() -> None:
    assert normalize_path("c:\\doc.md") == normalize_path("C:\\doc.md")


def test_windows_paths_untouched_on_other_platforms(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(paths.sys, "platform", "darwin")
    assert not normalize_path("C:/x").as_posix().startswith("/mnt/")


def test_relative_paths_become_absolute(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert normalize_path("docs") == tmp_path.resolve() / "docs"


def test_home_is_expanded() -> None:
    assert normalize_path("~/notes") == Path.home().resolve() / "notes"


# ── project folders ──────────────────────────────────────────────────


def test_project_root_is_the_repository_in_a_checkout() -> None:
    root = project_root()
    assert (root / "pyproject.toml").is_file()
    assert default_input_dir() == root / "input"
    assert default_output_dir() == root / "output"


def test_project_root_falls_back_to_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_module = tmp_path / "site" / "pkg" / "markdown_to_pdf" / "paths.py"
    monkeypatch.setattr(paths, "__file__", str(fake_module))
    monkeypatch.chdir(tmp_path)
    assert project_root() == tmp_path
