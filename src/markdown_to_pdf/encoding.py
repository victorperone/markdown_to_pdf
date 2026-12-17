"""Robust decoding of Markdown files.

Markdown files produced on Windows machines, by OCR pipelines or by
legacy editors are not always UTF-8. This module reads the raw bytes
**once** and picks the right codec using, in order:

1. a UTF-32 byte order mark (BOM),
2. a UTF-16 BOM,
3. strict UTF-8 (with or without BOM),
4. CP1252 (Windows Western European) as a lossy last resort.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# UTF-32 BOMs must be checked BEFORE UTF-16 ones: the UTF-32 LE BOM
# (FF FE 00 00) starts with the UTF-16 LE BOM (FF FE) and would
# otherwise be misdetected.
_UTF32_BOMS = (b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")
_UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")


@dataclass(frozen=True, slots=True)
class DecodedText:
    """Text decoded from a Markdown file.

    Attributes:
        text: The decoded Unicode text (BOM removed).
        encoding: Name of the codec that was used.
    """

    text: str
    encoding: str

    @property
    def is_fallback(self) -> bool:
        """Whether a codec other than plain UTF-8 had to be used."""
        return self.encoding != "utf-8"

    @property
    def warning(self) -> str:
        """Human-readable note for non-UTF-8 inputs (else empty)."""
        if not self.is_fallback:
            return ""
        return f"read as {self.encoding.upper()}"


def decode_markdown_bytes(raw: bytes) -> DecodedText:
    """Decode raw Markdown bytes, detecting the most likely encoding.

    Args:
        raw: File contents.

    Returns:
        The decoded text and the codec that produced it.

    Raises:
        UnicodeDecodeError: If the data has a UTF-16/UTF-32 BOM but is
            not valid in that encoding.
    """
    if raw.startswith(_UTF32_BOMS):
        return DecodedText(raw.decode("utf-32"), "utf-32")

    if raw.startswith(_UTF16_BOMS):
        return DecodedText(raw.decode("utf-16"), "utf-16")

    try:
        # "utf-8-sig" transparently strips an optional UTF-8 BOM.
        return DecodedText(raw.decode("utf-8-sig"), "utf-8")
    except UnicodeDecodeError:
        # CP1252 leaves five bytes undefined (0x81, 0x8D, 0x8F, 0x90,
        # 0x9D). errors="replace" maps them to U+FFFD instead of
        # crashing, and the quality checks later report them.
        return DecodedText(raw.decode("cp1252", errors="replace"), "cp1252")


def read_markdown(path: Path) -> DecodedText:
    """Read and decode a Markdown file.

    Args:
        path: File to read.

    Returns:
        The decoded text and the codec that produced it.

    Raises:
        OSError: If the file cannot be read.
        UnicodeDecodeError: See :func:`decode_markdown_bytes`.
    """
    return decode_markdown_bytes(path.read_bytes())
