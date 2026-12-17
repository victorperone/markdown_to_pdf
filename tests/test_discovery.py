"""Tests for :mod:`markdown_to_pdf.discovery`."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from markdown_to_pdf.discovery import (
    find_markdown_files,
    find_name_collisions,
    pdf_path_for,
)


def test_only_markdown_extensions_are_found(
    tmp_path: Path, write_file: Callable[..., Path]
) -> None:
    write_file("a.md")
    write_file("b.MARKDOWN")
    write_file("c.txt")
    write_file("d.pdf")
    names = [p.name for p in find_markdown_files(tmp_path)]
    assert names == ["a.md", "b.MARKDOWN"]


def test_non_recursive_by_default(
    tmp_path: Path, write_file: Callable[..., Path]
) -> None:
    write_file("top.md")
    write_file("sub/nested.md")
    assert [p.name for p in find_markdown_files(tmp_path)] == ["top.md"]


def test_recursive_finds_nested_files(
    tmp_path: Path, write_file: Callable[..., Path]
) -> None:
    write_file("top.md")
    write_file("sub/deeper/nested.md")
    found = find_markdown_files(tmp_path, recursive=True)
    assert [p.relative_to(tmp_path).as_posix() for p in found] == [
        "sub/deeper/nested.md",
        "top.md",
    ]


def test_hidden_files_and_folders_are_skipped(
    tmp_path: Path, write_file: Callable[..., Path]
) -> None:
    write_file(".hidden.md")
    write_file(".git/notes.md")
    write_file("visible.md")
    found = find_markdown_files(tmp_path, recursive=True)
    assert [p.name for p in found] == ["visible.md"]


def test_excluded_folder_is_skipped(
    tmp_path: Path, write_file: Callable[..., Path]
) -> None:
    write_file("doc.md")
    write_file("out/copied.md")
    found = find_markdown_files(
        tmp_path, recursive=True, exclude=tmp_path / "out"
    )
    assert [p.name for p in found] == ["doc.md"]


def test_single_file_input(write_file: Callable[..., Path]) -> None:
    path = write_file("only.md")
    assert find_markdown_files(path) == [path]


def test_single_non_markdown_file_input(
    write_file: Callable[..., Path],
) -> None:
    assert find_markdown_files(write_file("notes.txt")) == []


def test_pdf_path_mirrors_sub_folders(tmp_path: Path) -> None:
    source = tmp_path / "in"
    source.mkdir()
    target = pdf_path_for(source / "a" / "b.md", source, tmp_path / "out")
    assert target == tmp_path / "out" / "a" / "b.pdf"


def test_pdf_path_for_single_file(write_file: Callable[..., Path]) -> None:
    path = write_file("docs/readme.markdown")
    target = pdf_path_for(path, path, Path("/out"))
    assert target == Path("/out/readme.pdf")


def test_case_insensitive_collisions_are_detected() -> None:
    targets = [Path("/o/Report.pdf"), Path("/o/report.pdf"), Path("/o/x.pdf")]
    assert find_name_collisions(targets) == [
        [Path("/o/Report.pdf"), Path("/o/report.pdf")]
    ]


def test_no_collisions() -> None:
    assert find_name_collisions([Path("/o/a.pdf"), Path("/o/b.pdf")]) == []
