# Converter Test Report

Fixture document for the Markdown → PDF integration tests.
Unicode check: Relatório, ação, naïve, Ωmega.

## Section with a Narrow Table

| Column A | Column B | Column C |
|----------|----------|----------|
| Data 1   | Data 2   | Data 3   |
| Data 4   | Data 5   | Data 6   |

## Wide Table — Automatic Landscape Detection

| Engine | Document | Char Sim. | Word Sim. | Overlap | Status |
|--------|----------|-----------|-----------|---------|--------|
| tesseract | doc_v3 | 0.8528 | 0.8934 | 0.9183 | evaluated |
| docling | doc_v3 | 0.5672 | 0.6399 | 0.6711 | evaluated |
| pymupdf | doc_v3 | 0.8256 | 0.8366 | 0.8826 | evaluated |
| paddleocr | doc_v3 | 0.9879 | 0.9843 | 0.9872 | evaluated |
| easyocr | doc_v3 | 0.9874 | 0.9846 | 0.9880 | evaluated |

## Section After the Wide Table

This paragraph comes after the wide table and confirms that the
document returns to portrait orientation after the landscape section.
