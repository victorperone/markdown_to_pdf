"""Checks for optional and system-level dependencies.

WeasyPrint relies on native libraries (Pango, HarfBuzz, Fontconfig)
loaded at import time, and PyMuPDF is an optional extra. Checking
them up front lets the CLI fail once with an actionable message
instead of failing every single file.
"""

from __future__ import annotations

import contextlib
import io
from types import ModuleType

QA_INSTALL_HINT = "pip install -e '.[qa]'"

_APT_HINT = (
    "Install the system libraries, e.g. on Debian/Ubuntu/WSL2:\n"
    "  sudo apt install libpango-1.0-0 libpangoft2-1.0-0 "
    "libharfbuzz-subset0 fonts-dejavu-core"
)

_CONDA_HINT = (
    "This is a known clash between Conda/Miniconda's libffi and the "
    "system GLib.\nUse a virtual environment created from the system "
    "Python, or see docs/troubleshooting.md for alternatives."
)


class MissingDependencyError(RuntimeError):
    """An optional dependency required by a command is missing."""


def import_pymupdf() -> ModuleType:
    """Import PyMuPDF, used by the quality-assurance commands.

    Returns:
        The ``pymupdf`` module.

    Raises:
        MissingDependencyError: If PyMuPDF is not installed.
    """
    try:
        import pymupdf
    except ImportError as error:
        raise MissingDependencyError(
            "PyMuPDF is required by this command. "
            f"Install it with: {QA_INSTALL_HINT}"
        ) from error
    return pymupdf


def weasyprint_problem() -> str | None:
    """Diagnose whether WeasyPrint can be imported.

    Returns:
        ``None`` when WeasyPrint works, otherwise a message explaining
        how to fix the environment.
    """
    # WeasyPrint prints its own banner to stdout when native libraries
    # are missing; capture it so the CLI shows a single clean message.
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            import weasyprint  # noqa: F401
    except ImportError:
        return "WeasyPrint is not installed. Run: pip install -e ."
    except OSError as error:
        reason = str(error).splitlines()[0]
        conda_clash = "LIBFFI" in reason or "ffi_type" in reason
        hint = _CONDA_HINT if conda_clash else _APT_HINT
        return f"WeasyPrint cannot load a native library: {reason}\n{hint}"
    return None
