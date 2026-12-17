#!/usr/bin/env python3
"""Regenerate the showcase PDF and the README preview image.

Run from the repository root after changing the stylesheet or the
renderer::

    python scripts/render_showcase.py

Outputs:
    examples/showcase.pdf          Sample PDF linked from the README.
    assets/showcase-preview.png    Side-by-side preview of three pages.

Requires the ``qa`` extra (PyMuPDF) in addition to the package itself.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pymupdf

from markdown_to_pdf.converter import ConversionOptions, Status, convert_file

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples" / "showcase.md"
PDF = ROOT / "examples" / "showcase.pdf"
PREVIEW = ROOT / "assets" / "showcase-preview.png"

#: (page index, caption) of the pages shown in the preview.
PAGES = [
    (0, "Typography, lists and tables"),
    (1, "Syntax highlighting and images"),
    (2, "Wide table rotated to landscape"),
]

SCALE = 0.42  # page size in the preview relative to A4
MARGIN = 28  # outer margin, in points
GAP = 26  # space between pages, in points
CAPTION = 30  # height reserved below the pages for captions
ZOOM = 2.5  # rasterisation zoom (higher = sharper PNG)

BACKGROUND = (0.965, 0.973, 0.980)  # GitHub-like light grey
SHADOW = (0.80, 0.83, 0.87)
CAPTION_COLOR = (0.29, 0.33, 0.41)


def render_pdf() -> None:
    """Convert ``examples/showcase.md`` into a PDF next to it."""
    result = convert_file(SOURCE, PDF, ConversionOptions(force=True))
    if result.status is not Status.CONVERTED:
        sys.exit(f"conversion failed: {result.detail}")
    print(f"wrote {PDF.relative_to(ROOT)} ({result.size_bytes} bytes)")


def render_preview() -> None:
    """Compose the selected pages side by side and save a PNG."""
    with pymupdf.open(str(PDF)) as source:
        sizes = [source[index].rect * SCALE for index, _ in PAGES]
        width = (
            2 * MARGIN + sum(r.width for r in sizes) + GAP * (len(sizes) - 1)
        )
        height = 2 * MARGIN + max(r.height for r in sizes) + CAPTION

        with pymupdf.open() as canvas:
            page = canvas.new_page(width=width, height=height)
            page.draw_rect(page.rect, color=None, fill=BACKGROUND)

            left = MARGIN
            tallest = max(r.height for r in sizes)
            for (index, caption), size in zip(PAGES, sizes, strict=True):
                # Align pages on their vertical centre.
                top = MARGIN + (tallest - size.height) / 2
                frame = pymupdf.Rect(
                    left, top, left + size.width, top + size.height
                )
                shadow = pymupdf.Rect(frame)
                shadow.x0, shadow.x1 = frame.x0 + 2, frame.x1 + 2
                shadow.y0, shadow.y1 = frame.y0 + 3, frame.y1 + 3
                page.draw_rect(shadow, color=None, fill=SHADOW)
                page.draw_rect(frame, color=SHADOW, fill=(1, 1, 1))
                page.show_pdf_page(frame, source, index)
                page.insert_textbox(
                    pymupdf.Rect(
                        frame.x0,
                        MARGIN + tallest + 10,
                        frame.x1,
                        height - 4,
                    ),
                    caption,
                    fontsize=9,
                    fontname="helv",
                    color=CAPTION_COLOR,
                    align=pymupdf.TEXT_ALIGN_CENTER,
                )
                left += size.width + GAP

            pixmap = page.get_pixmap(matrix=pymupdf.Matrix(ZOOM, ZOOM))
            pixmap.save(str(PREVIEW))
    print(
        f"wrote {PREVIEW.relative_to(ROOT)} ({pixmap.width}x{pixmap.height})"
    )


if __name__ == "__main__":
    render_pdf()
    render_preview()
