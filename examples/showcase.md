---
title: markdown-to-pdf Feature Showcase
author: Victor Perone
lang: en
---

# markdown-to-pdf — Feature Showcase

This document demonstrates every Markdown feature supported by the
converter. Convert it with `md2pdf convert examples/showcase.md` and
compare the result with `output/showcase.pdf`.

> **Note** — single line breaks are preserved by default (hard breaks),
> which keeps the layout of OCR output and plain-text notes intact.
> Use `--no-hard-breaks` for standard CommonMark behaviour.

## Text formatting

Regular text with **bold**, *italic*, ~~strikethrough~~, `inline code`
and a [link to the project](https://github.com/victorperone/markdown_to_pdf).
Unicode is fully supported: café, ação, naïve, Ωmega, €100, →, ✓.

## Lists

1. Put Markdown files in `input/`
2. Run `md2pdf convert`
3. Collect the PDFs in `output/`

- [x] Automatic landscape pages for wide tables
- [x] Syntax highlighting for fenced code blocks
- [x] Incremental builds (unchanged files are skipped)
- [ ] Your next feature request

Definition lists
: Rendered as `<dl>` with bold terms.

Front matter
: `title`, `author` and `lang` are written to the PDF metadata.

## A narrow table stays in portrait

| Encoding | BOM | Detected |
|----------|-----|----------|
| UTF-8 | optional | ✓ |
| UTF-16 | required | ✓ |
| UTF-32 | required | ✓ |
| CP1252 | — | fallback |

## Code blocks

```python
from pathlib import Path

from markdown_to_pdf.converter import convert_file


def build(source: Path) -> None:
    """Convert one Markdown file next to the output folder."""
    result = convert_file(source, Path("output") / f"{source.stem}.pdf")
    print(result.status, result.size_bytes)
```

```bash
md2pdf convert input/ --recursive --jobs 4
md2pdf verify && md2pdf compare --min-coverage 0.9
```

## Images

Relative image paths are resolved against the Markdown file's folder:

![Throughput chart](images/throughput.svg)

## Wide table — rotated to landscape automatically

| Engine | Document | Char similarity | Word similarity | Overlap | Pages | Status |
|--------|----------|-----------------|-----------------|---------|-------|--------|
| tesseract | contract_v3 | 0.8528 | 0.8934 | 0.9183 | 12 | evaluated |
| docling | contract_v3 | 0.5672 | 0.6399 | 0.6711 | 12 | evaluated |
| pymupdf | contract_v3 | 0.8256 | 0.8366 | 0.8826 | 12 | evaluated |
| paddleocr | contract_v3 | 0.9879 | 0.9843 | 0.9872 | 12 | evaluated |
| easyocr | contract_v3 | 0.9874 | 0.9846 | 0.9880 | 12 | evaluated |

## Back to portrait

After a landscape section the document automatically returns to
portrait pages. Footnotes are collected at the end of the
document.[^1]

:::landscape
### Manual landscape section

Any content can be forced onto a landscape page with a
`:::landscape` container — handy for wide diagrams or long code.
:::

## Wrapping up

Run the quality checks after converting a batch:
`md2pdf verify` checks structure, `md2pdf compare` checks content —
without ever printing the documents themselves.

[^1]: Footnotes are rendered with back-references.
