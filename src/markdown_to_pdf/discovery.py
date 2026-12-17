"""Discovery of Markdown files and mapping to their PDF targets."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path

MARKDOWN_EXTENSIONS = frozenset({".md", ".markdown"})


def is_markdown(path: Path) -> bool:
    """Whether ``path`` is a regular file with a Markdown extension."""
    return path.is_file() and path.suffix.lower() in MARKDOWN_EXTENSIONS


def find_markdown_files(
    source: Path,
    *,
    recursive: bool = False,
    exclude: Path | None = None,
) -> list[Path]:
    """List the Markdown files to process.

    Args:
        source: A single Markdown file or a folder.
        recursive: Also look inside sub-folders.
        exclude: Folder to skip while recursing (typically the output
            folder when it lives inside the input folder).

    Returns:
        Sorted list of Markdown files. Hidden files and folders
        (starting with ``.``) are ignored.
    """
    if source.is_file():
        return [source] if is_markdown(source) else []

    candidates = source.rglob("*") if recursive else source.iterdir()
    excluded = exclude.resolve() if exclude is not None else None
    found: list[Path] = []
    for path in candidates:
        relative = path.relative_to(source)
        if any(part.startswith(".") for part in relative.parts):
            continue
        if excluded is not None and excluded in path.resolve().parents:
            continue
        if is_markdown(path):
            found.append(path)
    return sorted(found)


def pdf_path_for(markdown: Path, source_root: Path, output_root: Path) -> Path:
    """Map a Markdown file to the PDF it produces.

    Sub-folder structure below ``source_root`` is mirrored inside
    ``output_root``. ``docs/a/b.md`` -> ``output/a/b.pdf``.

    Args:
        markdown: The Markdown file.
        source_root: Folder (or single file) given as input.
        output_root: Destination folder.

    Returns:
        Path of the PDF file.
    """
    if source_root.is_file():
        return output_root / f"{markdown.stem}.pdf"
    relative = markdown.relative_to(source_root)
    return output_root / relative.with_suffix(".pdf")


def find_name_collisions(targets: Iterable[Path]) -> list[list[Path]]:
    """Find targets that clash on case-insensitive file systems.

    ``Report.md`` and ``report.markdown`` both map to ``report.pdf`` on
    NTFS (``/mnt/c`` under WSL2). Converting both would silently
    overwrite one PDF with the other, so the clash is reported first.

    Args:
        targets: PDF paths that are about to be written.

    Returns:
        Groups of two or more paths that collide.
    """
    groups: defaultdict[str, list[Path]] = defaultdict(list)
    for target in targets:
        groups[str(target).casefold()].append(target)
    return [paths for paths in groups.values() if len(paths) > 1]
