r"""Path helpers shared by every command.

Two concerns live here:

* **Default folders.** The project ships with ``input/`` (Markdown to
  convert) and ``output/`` (generated PDFs) next to ``pyproject.toml``.
  When the package runs from a source checkout (``pip install -e .``)
  those folders are found no matter which directory the command is
  started from. Otherwise (e.g. inside Docker) they are resolved
  relative to the current working directory.

* **WSL2 interoperability.** Users on WSL2 often copy paths from
  Windows Explorer (``C:\Users\me\docs``). On Linux those are
  translated to their ``/mnt/<drive>/...`` equivalent.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

INPUT_DIR_NAME = "input"
OUTPUT_DIR_NAME = "output"

# Default mount point of Windows drives inside WSL2.
WSL_MOUNT_ROOT = Path("/mnt")

# "C:", "C:\", "C:\foo\bar" or "C:/foo/bar" (drive letter + optional
# path).
_WINDOWS_PATH_RE = re.compile(r"^([a-zA-Z]):(?:[\\/](.*))?$")


def project_root() -> Path:
    """Return the directory that holds ``input/`` and ``output/``.

    Returns:
        The repository root when running from a source checkout,
        otherwise the current working directory.
    """
    # src/markdown_to_pdf/paths.py -> parents[2] is the repository root.
    candidate = Path(__file__).resolve().parents[2]
    is_checkout = (candidate / "pyproject.toml").is_file() and (
        candidate / "src" / "markdown_to_pdf"
    ).is_dir()
    return candidate if is_checkout else Path.cwd()


def default_input_dir() -> Path:
    """Return the default folder where Markdown files are placed."""
    return project_root() / INPUT_DIR_NAME


def default_output_dir() -> Path:
    """Return the default folder where PDFs are written."""
    return project_root() / OUTPUT_DIR_NAME


def windows_to_wsl(path: str, mount_root: Path = WSL_MOUNT_ROOT) -> Path:
    r"""Translate a Windows drive path into its WSL2 mount equivalent.

    Args:
        path: A path such as ``C:\Users\me`` or ``D:/data``.
        mount_root: Where WSL mounts Windows drives (``/mnt``).

    Returns:
        For example ``/mnt/c/Users/me``.

    Raises:
        ValueError: If ``path`` is not a Windows drive path.
    """
    match = _WINDOWS_PATH_RE.match(path)
    if match is None:
        raise ValueError(f"not a Windows drive path: {path!r}")
    drive = match.group(1).lower()
    rest = (match.group(2) or "").replace("\\", "/")
    return mount_root / drive / rest if rest else mount_root / drive


def normalize_path(raw: str) -> Path:
    """Turn user input into a usable :class:`~pathlib.Path`.

    Surrounding whitespace and quotes (common when pasting paths) are
    removed, ``~`` is expanded and, on Linux, Windows drive paths are
    translated with :func:`windows_to_wsl`.

    Args:
        raw: Path exactly as typed by the user.

    Returns:
        An absolute path.
    """
    cleaned = raw.strip().strip('"').strip("'")
    if sys.platform.startswith("linux") and _WINDOWS_PATH_RE.match(cleaned):
        return windows_to_wsl(cleaned)
    return Path(cleaned).expanduser().resolve()
