"""Privacy-preserving comparison of Markdown sources and their PDFs.

The comparison detects, **without exposing any document content**:

========================  ======================================
Problem                   Metric
========================  ======================================
Missing/reordered text    Line similarity (``SequenceMatcher``)
Missing/reordered words   Word sequence similarity
Missing words             Coverage of unique words
Broken characters         Count of U+FFFD replacement characters
Lost/shuffled tables      Column count + hashed header labels
========================  ======================================

How privacy is preserved:

* ``SequenceMatcher`` only returns a ratio between 0 and 1.
* Word sets are compared by intersection size only.
* Table headers are compared through truncated SHA-256 hashes.
* No line of content is ever printed or written to disk.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from markdown_it.token import Token

from markdown_to_pdf.deps import import_pymupdf
from markdown_to_pdf.encoding import read_markdown
from markdown_to_pdf.renderer import RenderOptions, get_parser

#: Words shorter than this are ignored (articles, prepositions...).
MIN_WORD_LENGTH = 4

#: Lines shorter than this are ignored (formatting noise).
MIN_LINE_LENGTH = 5

#: Unicode replacement character, the trace of a decoding error.
REPLACEMENT_CHAR = "�"

# A word is a run of letters/digits (any script). The underscore is
# excluded so that ``snake_case`` counts as two words on both sides.
_WORD_RE = re.compile(rf"[^\W_]{{{MIN_WORD_LENGTH},}}")
_WHITESPACE_RE = re.compile(r"\s+")
# Bullets: Markdown markers, PDF bullets (• ◦ ▪) and task
# list boxes (☐ ☑).
_LIST_MARKER_RE = re.compile(
    r"^(?:[-*+\u2022\u25e6\u25aa\u2610\u2611]|\d+[.)])\s+"
)
_FOOTER_RE = re.compile(r"^page \d+ of \d+$")

#: Table detection needs PyMuPDF 2.0+ (which requires Python 3.11+).
#: Older releases report the striped rows of styled tables as separate
#: one-row tables, so table checks are skipped on them.
MIN_PYMUPDF_FOR_TABLES = (2, 0)

# Words whose vertical centres differ by less than this (in points)
# belong to the same visual line.
_LINE_TOLERANCE = 2.0

# Markdown syntax removed before comparing (order matters). Code is
# kept because the PDF shows it; only the fences and backticks go.
_MARKDOWN_SYNTAX = [
    (re.compile(r"\A---\n.*?\n---\n", re.DOTALL), " "),  # front matter
    (re.compile(r"^\s*(?:```|~~~).*$", re.MULTILINE), " "),  # fences
    (re.compile(r"`([^`\n]+)`"), r"\1"),  # inline code -> text
    (re.compile(r"!\[[^\]]*\]\([^)]*\)"), " "),  # images
    (re.compile(r"\[([^\]]+)\]\([^)]*\)"), r" \1 "),  # links -> text
    (re.compile(r"\[\^[^\]]+\]:?"), " "),  # footnote markers
    (re.compile(r"^\s*:::.*$", re.MULTILINE), " "),  # containers
    (re.compile(r"^\|?[\s\-:|]+\|[\s\-:|]*$", re.MULTILINE), " "),
    (re.compile(r"\[[ xX]\]\s"), " "),  # task list boxes
    (re.compile(r"<[^>\n]+>"), " "),  # raw HTML tags
]

# Symbols removed from BOTH sides: Markdown markers (emphasis,
# headings, quotes, table pipes) and their literal look-alikes in the
# PDF text, so that both sides are normalised the same way.
_SYMBOLS_RE = re.compile(r"[#*_~>|\\]")


@dataclass(frozen=True)
class CompareSettings:
    """Thresholds and limits of a comparison run.

    Attributes:
        min_coverage: Minimum share of unique Markdown words that must
            appear in the PDF.
        min_similarity: Minimum line sequence similarity.
        min_word_similarity: Minimum word sequence similarity (``0``
            disables the check).
        max_lines: Lines compared per file (``0`` = unlimited).
        max_words: Words compared per file (``0`` = unlimited).
        max_table_pages: PDF pages scanned for tables (``0`` = all).
        check_tables: Whether to compare table structure.
    """

    min_coverage: float = 0.80
    min_similarity: float = 0.75
    min_word_similarity: float = 0.0
    max_lines: int = 2000
    max_words: int = 20_000
    max_table_pages: int = 50
    check_tables: bool = True


@dataclass(frozen=True)
class TableShape:
    """Anonymised shape of a table.

    Attributes:
        columns: Number of columns.
        header_hashes: One short hash per header cell.
        page: PDF page index (``-1`` for Markdown tables).
    """

    columns: int
    header_hashes: tuple[str, ...]
    page: int = -1


@dataclass
class CompareResult:
    """Metrics for one Markdown/PDF pair.

    Attributes:
        markdown: Source Markdown file.
        pdf: Generated PDF file.
        line_similarity: Line sequence similarity (0-1).
        word_similarity: Word sequence similarity (0-1).
        coverage: Share of unique Markdown words found in the PDF.
        encoding_errors: Replacement characters found in the PDF.
        tables_summary: ``"pdf/md"`` table counts or a status word.
        analysed: Whether the PDF could be read and measured.
        problems: Diagnostics; empty when everything looks fine.
    """

    markdown: Path
    pdf: Path
    analysed: bool = False
    line_similarity: float = 0.0
    word_similarity: float = 0.0
    coverage: float = 0.0
    encoding_errors: int = 0
    tables_summary: str = "-"
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """Whether no problem was found."""
        return not self.problems


# ── Text normalisation (identical for both sides) ───────────────────


def strip_markdown(text: str) -> str:
    """Remove Markdown syntax, keeping the visible text.

    Args:
        text: Markdown source.

    Returns:
        Plain text with the same line structure.
    """
    for pattern, replacement in _MARKDOWN_SYNTAX:
        text = pattern.sub(replacement, text)
    return _SYMBOLS_RE.sub(" ", text)


def normalize_lines(text: str) -> list[str]:
    """Split text into comparable lines.

    Whitespace is collapsed, case is folded, list bullets are removed
    and short lines as well as page footers are dropped.

    Args:
        text: Plain text.

    Returns:
        Normalised lines.
    """
    lines = []
    for raw_line in text.splitlines():
        line = _WHITESPACE_RE.sub(" ", raw_line).strip().lower()
        line = _LIST_MARKER_RE.sub("", line)
        if len(line) >= MIN_LINE_LENGTH and not _FOOTER_RE.match(line):
            lines.append(line)
    return lines


def extract_words(text: str) -> list[str]:
    """Return the words of ``text`` in order, lower-cased."""
    return _WORD_RE.findall(text.lower())


def hash_label(label: str) -> str:
    """Return an irreversible short fingerprint of a header label."""
    normalized = _WHITESPACE_RE.sub(" ", label).strip().lower()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:8]


def _limit(items: list[str], limit: int) -> list[str]:
    """Truncate ``items`` to ``limit`` entries (``0`` = no limit)."""
    return items[:limit] if limit > 0 else items


# ── Tables ───────────────────────────────────────────────────────────


def _inline_text(token: Token) -> str:
    """Visible text of an inline token (formatting markers removed)."""
    parts = [
        child.content
        for child in token.children or []
        if child.type in ("text", "code_inline")
    ]
    return "".join(parts)


def markdown_tables(text: str) -> list[TableShape]:
    """List the tables of a Markdown document.

    The real Markdown parser is used, so tables without leading pipes
    are found and tables inside code blocks are ignored.

    Args:
        text: Markdown source.

    Returns:
        One :class:`TableShape` per table, in document order.
    """
    parser = get_parser(RenderOptions(highlight_code=False))
    tables: list[TableShape] = []
    header: list[str] | None = None
    for token in parser.parse(text):
        if token.type == "thead_open":
            header = []
        elif token.type == "thead_close" and header is not None:
            hashes = tuple(hash_label(cell) for cell in header)
            tables.append(TableShape(len(header), hashes))
            header = None
        elif token.type == "inline" and header is not None:
            header.append(_inline_text(token))
    return tables


def merge_continued_tables(tables: Sequence[TableShape]) -> list[TableShape]:
    """Merge tables that continue on the next PDF page.

    A long table is split over several pages and its header row is
    repeated, so PDF table detection reports it several times. A table
    is treated as a continuation when it is the first one on the page
    right after the previous table and has the very same header.

    Args:
        tables: PDF tables in page order.

    Returns:
        Tables with continuations merged into their first part.
    """
    merged: list[TableShape] = []
    for table in tables:
        if merged:
            previous = merged[-1]
            is_continuation = (
                table.page == previous.page + 1
                and table.header_hashes
                and table.header_hashes == previous.header_hashes
            )
            if is_continuation:
                # Keep the first part, but move it to the latest page
                # so a third part is merged as well.
                merged[-1] = TableShape(
                    previous.columns, previous.header_hashes, table.page
                )
                continue
        merged.append(table)
    return merged


def compare_tables(
    markdown: Sequence[TableShape], pdf: Sequence[TableShape]
) -> tuple[str, list[str]]:
    """Compare table counts, column counts and header order.

    Args:
        markdown: Tables found in the Markdown.
        pdf: Tables detected in the PDF.

    Returns:
        ``(summary, problems)``.
    """
    if not markdown and not pdf:
        return "none", []

    problems = []
    if len(markdown) != len(pdf):
        problems.append(
            f"table count differs: md={len(markdown)} pdf={len(pdf)}"
        )

    for number, (md_table, pdf_table) in enumerate(
        zip(markdown, pdf, strict=False), start=1
    ):
        if md_table.columns != pdf_table.columns:
            problems.append(
                f"table {number}: {md_table.columns} columns in md, "
                f"{pdf_table.columns} in pdf"
            )
        elif (
            md_table.header_hashes
            and pdf_table.header_hashes
            and md_table.header_hashes != pdf_table.header_hashes
        ):
            same_set = sorted(md_table.header_hashes) == sorted(
                pdf_table.header_hashes
            )
            problems.append(
                f"table {number}: columns in the wrong order"
                if same_set
                else f"table {number}: header contents changed"
            )

    return f"{len(pdf)}/{len(markdown)}", problems


# ── PDF analysis ─────────────────────────────────────────────────────


@dataclass
class _PdfContent:
    """Normalised data extracted from a PDF (kept in memory only)."""

    lines: list[str]
    words: list[str]
    encoding_errors: int
    tables: list[TableShape]
    tables_detected: bool


def _analyse_pdf(pdf: Path, max_table_pages: int | None) -> _PdfContent:
    """Extract normalised text and table shapes from a PDF.

    Args:
        pdf: PDF file.
        max_table_pages: Pages scanned for tables (``0`` = all pages,
            ``None`` = skip table detection).

    Returns:
        Normalised content, kept in memory only.
    """
    pymupdf = import_pymupdf()
    tables: list[TableShape] = []
    detected = max_table_pages is not None
    with pymupdf.open(str(pdf)) as document:
        raw_text = "".join(page.get_text() for page in document)
        visual_lines = [
            line for page in document for line in _visual_lines(page)
        ]
        if max_table_pages is not None:
            try:
                tables = _detect_tables(document, max_table_pages)
            except Exception:  # table detection is best effort
                detected = False

    # Drop the "Page X of Y" footers added by the default stylesheet.
    text = "\n".join(
        line
        for line in visual_lines
        if not _FOOTER_RE.match(line.strip().lower())
    )
    return _PdfContent(
        lines=normalize_lines(_SYMBOLS_RE.sub(" ", text)),
        words=extract_words(text),
        encoding_errors=raw_text.count(REPLACEMENT_CHAR),
        tables=merge_continued_tables(tables),
        tables_detected=detected,
    )


def _visual_lines(page: Any) -> list[str]:
    """Rebuild the visual lines of a PDF page.

    PDF text extraction returns every table cell as a separate line,
    while a Markdown table row is a single line. Grouping words that
    share the same vertical position gives lines that match the
    Markdown structure, including table rows.

    Args:
        page: A ``pymupdf.Page``.

    Returns:
        Lines of text, top to bottom.
    """
    words = sorted(
        page.get_text("words"),
        key=lambda word: ((word[1] + word[3]) / 2, word[0]),
    )
    groups: list[list[Any]] = []
    line_center = 0.0
    for word in words:
        center = (word[1] + word[3]) / 2
        if not groups or abs(center - line_center) > _LINE_TOLERANCE:
            groups.append([])
            line_center = center
        groups[-1].append(word)
    return [
        " ".join(word[4] for word in sorted(group, key=lambda w: w[0]))
        for group in groups
    ]


def table_detection_supported() -> bool:
    """Tell whether the installed PyMuPDF detects tables reliably.

    Returns:
        ``True`` for PyMuPDF 2.0 or newer.
    """
    pymupdf = import_pymupdf()
    version = tuple(getattr(pymupdf, "pymupdf_version_tuple", (0,)))
    return version >= MIN_PYMUPDF_FOR_TABLES


def _detect_tables(document: Any, max_pages: int) -> list[TableShape]:
    """Detect tables page by page with PyMuPDF.

    Args:
        document: An open ``pymupdf.Document``.
        max_pages: Pages to scan (``0`` = all).

    Returns:
        Table shapes in page order.
    """
    tables: list[TableShape] = []
    for index, page in enumerate(document):
        if max_pages and index >= max_pages:
            break
        for table in page.find_tables():
            hashes: tuple[str, ...] = ()
            header = getattr(table, "header", None)
            if header is not None and header.names:
                hashes = tuple(hash_label(name or "") for name in header.names)
            tables.append(TableShape(table.col_count, hashes, index))
    return tables


def _sequence_ratio(
    expected: Sequence[str], actual: Sequence[str], *, autojunk: bool
) -> float:
    """Similarity of two sequences with ``SequenceMatcher``.

    Args:
        expected: Items from the Markdown side.
        actual: Items from the PDF side.
        autojunk: Passed to ``SequenceMatcher``.

    Returns:
        ``1.0`` when the Markdown side is empty (nothing can be
        missing), ``0.0`` when only the PDF side is empty, otherwise
        the matcher ratio.
    """
    if not expected:
        return 1.0
    if not actual:
        return 0.0
    matcher = SequenceMatcher(None, expected, actual, autojunk=autojunk)
    return matcher.ratio()


# ── Public API ───────────────────────────────────────────────────────


def compare_pair(
    markdown: Path,
    pdf: Path,
    settings: CompareSettings | None = None,
) -> CompareResult:
    """Compare a Markdown file with the PDF generated from it.

    Args:
        markdown: Source Markdown file.
        pdf: PDF generated from it.
        settings: Thresholds and limits (defaults when omitted).

    Returns:
        Metrics and the list of detected problems.
    """
    settings = settings or CompareSettings()
    result = CompareResult(markdown=markdown, pdf=pdf)

    try:
        source = read_markdown(markdown).text
    except (OSError, UnicodeDecodeError) as error:
        result.problems.append(
            f"cannot read the Markdown file: {type(error).__name__}"
        )
        return result

    plain = strip_markdown(source)
    md_lines = normalize_lines(plain)
    md_words = extract_words(plain)
    md_tables = markdown_tables(source) if settings.check_tables else []

    if not pdf.is_file():
        result.problems.append("PDF not found")
        return result

    scan_pages: int | None = None
    if settings.check_tables and table_detection_supported():
        scan_pages = settings.max_table_pages
    try:
        content = _analyse_pdf(pdf, scan_pages)
    except Exception as error:
        result.problems.append(f"cannot read the PDF: {type(error).__name__}")
        return result
    result.analysed = True

    # 1. Line order (sensitive to order and to line wrapping).
    result.line_similarity = _sequence_ratio(
        _limit(md_lines, settings.max_lines),
        _limit(content.lines, settings.max_lines),
        autojunk=True,
    )
    # 2. Word order (immune to line wrapping). autojunk=False keeps
    #    frequent words from being discarded as "junk".
    result.word_similarity = _sequence_ratio(
        _limit(md_words, settings.max_words),
        _limit(content.words, settings.max_words),
        autojunk=False,
    )
    # 3. Word coverage (order-insensitive).
    unique_md_words = set(md_words)
    result.coverage = (
        len(unique_md_words & set(content.words)) / len(unique_md_words)
        if unique_md_words
        else 1.0
    )
    # 4. Encoding errors.
    result.encoding_errors = content.encoding_errors

    # 5. Table structure.
    if not settings.check_tables:
        result.tables_summary = "skipped"
    elif content.tables_detected:
        summary, problems = compare_tables(md_tables, content.tables)
        result.tables_summary = summary
        result.problems.extend(problems)
    else:
        result.tables_summary = "n/a"

    _flag_thresholds(result, settings)
    return result


def _flag_thresholds(result: CompareResult, settings: CompareSettings) -> None:
    """Append a problem for every metric below its threshold."""
    if result.line_similarity < settings.min_similarity:
        result.problems.append(
            f"low line similarity ({result.line_similarity:.2f} < "
            f"{settings.min_similarity:.2f}): text may be out of order "
            "or truncated"
        )
    if (
        settings.min_word_similarity > 0
        and result.word_similarity < settings.min_word_similarity
    ):
        result.problems.append(
            f"low word similarity ({result.word_similarity:.2f} < "
            f"{settings.min_word_similarity:.2f}): words missing or "
            "reordered"
        )
    if result.coverage < settings.min_coverage:
        result.problems.append(
            f"low word coverage ({result.coverage:.2f} < "
            f"{settings.min_coverage:.2f}): words missing from the PDF"
        )
    if result.encoding_errors:
        result.problems.append(
            f"{result.encoding_errors} broken character(s) in the PDF"
        )
