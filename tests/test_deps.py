"""Tests for :mod:`markdown_to_pdf.deps`."""

from __future__ import annotations

import builtins
import sys
from collections.abc import Callable
from typing import Any

import pytest

from markdown_to_pdf.deps import (
    MissingDependencyError,
    import_pymupdf,
    weasyprint_problem,
)

_real_import = builtins.__import__


def _failing_import(module: str, error: Exception) -> Callable[..., Any]:
    """Build an ``__import__`` replacement that fails for ``module``."""

    def _import(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == module:
            raise error
        return _real_import(name, *args, **kwargs)

    return _import


@pytest.fixture
def without_module(monkeypatch: pytest.MonkeyPatch) -> Callable[..., None]:
    """Make ``import <module>`` raise ``error``."""

    def _apply(module: str, error: Exception) -> None:
        monkeypatch.delitem(sys.modules, module, raising=False)
        monkeypatch.setattr(
            builtins, "__import__", _failing_import(module, error)
        )

    return _apply


def test_missing_pymupdf_has_an_install_hint(
    without_module: Callable[..., None],
) -> None:
    without_module("pymupdf", ImportError("no module"))
    with pytest.raises(MissingDependencyError, match=r"\.\[qa\]"):
        import_pymupdf()


def test_missing_weasyprint(without_module: Callable[..., None]) -> None:
    without_module("weasyprint", ImportError("no module"))
    assert "not installed" in (weasyprint_problem() or "")


def test_missing_system_library(without_module: Callable[..., None]) -> None:
    without_module(
        "weasyprint", OSError("cannot load library 'libpango-1.0-0'")
    )
    problem = weasyprint_problem() or ""
    assert "libpango-1.0-0" in problem
    assert "sudo apt install" in problem


def test_conda_libffi_clash(without_module: Callable[..., None]) -> None:
    without_module(
        "weasyprint",
        OSError(
            "libgobject-2.0.so.0: undefined symbol: ffi_type_uint32, "
            "version LIBFFI_BASE_7.0"
        ),
    )
    problem = weasyprint_problem() or ""
    assert "Conda" in problem
    assert "troubleshooting" in problem
