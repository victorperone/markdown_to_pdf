"""Tests for :mod:`markdown_to_pdf.encoding`."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from markdown_to_pdf.encoding import (
    DecodedText,
    decode_markdown_bytes,
    read_markdown,
)


def test_plain_utf8_has_no_warning() -> None:
    decoded = decode_markdown_bytes("Olá mundo".encode())
    assert decoded == DecodedText("Olá mundo", "utf-8")
    assert not decoded.is_fallback
    assert decoded.warning == ""


def test_utf8_bom_is_stripped() -> None:
    decoded = decode_markdown_bytes(b"\xef\xbb\xbf" + "Olá".encode())
    assert decoded.text == "Olá"
    assert decoded.encoding == "utf-8"


def test_utf16_with_bom() -> None:
    decoded = decode_markdown_bytes("Olá".encode("utf-16"))
    assert decoded.text == "Olá"
    assert decoded.encoding == "utf-16"
    assert "UTF-16" in decoded.warning


@pytest.mark.parametrize("codec", ["utf-32-le", "utf-32-be"])
def test_utf32_is_not_mistaken_for_utf16(codec: str) -> None:
    """The UTF-32 LE BOM starts with the UTF-16 LE BOM (regression)."""
    bom = "﻿".encode(codec)
    decoded = decode_markdown_bytes(bom + "ABC".encode(codec))
    assert decoded.text == "ABC"
    assert decoded.encoding == "utf-32"
    assert "UTF-32" in decoded.warning


def test_cp1252_fallback() -> None:
    """0x80 is an invalid UTF-8 start byte but is € in CP1252."""
    decoded = decode_markdown_bytes(b"Price: \x80 100, caf\xe9")
    assert decoded.encoding == "cp1252"
    assert decoded.text == "Price: € 100, café"
    assert "CP1252" in decoded.warning


def test_cp1252_undefined_bytes_do_not_crash() -> None:
    """0x81 is undefined in CP1252 and becomes U+FFFD."""
    decoded = decode_markdown_bytes(b"a\x81b\xff")
    assert decoded.encoding == "cp1252"
    assert "�" in decoded.text


def test_read_markdown_reads_from_disk(
    write_file: Callable[..., Path],
) -> None:
    path = write_file("doc.md", "# Título\n")
    assert read_markdown(path).text == "# Título\n"


def test_read_markdown_missing_file(tmp_path: Path) -> None:
    with pytest.raises(OSError):
        read_markdown(tmp_path / "missing.md")
