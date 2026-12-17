"""Structural integrity checks for generated PDFs.

Only **structural metrics** are collected (sizes, page counts,
character counts, page orientation). No document content is printed
or stored, so the checks are safe to run on confidential files.

For each Markdown/PDF pair the verifier checks that:

* the PDF exists, is not empty and starts with the ``%PDF`` magic
  bytes;
* it can be opened and has at least one page;
* it contains extractable text;
* its *text ratio* (PDF characters / Markdown characters) is not
  suspiciously low compared to the rest of the batch.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from markdown_to_pdf.deps import import_pymupdf
from markdown_to_pdf.encoding import read_markdown
from markdown_to_pdf.reporting import median

#: Automatic threshold = this fraction of the batch median ratio.
AUTO_RATIO_FACTOR = 0.35

#: Lower bound of the automatic threshold. Documents made mostly of
#: code or tables naturally have a low ratio, so the automatic
#: threshold never drops below this value.
MIN_AUTO_RATIO = 0.05

#: A PDF without extractable text is only flagged when the Markdown
#: has more than this many characters.
MIN_CHARS_FOR_TEXT_CHECK = 100

_PDF_MAGIC = b"%PDF"


@dataclass
class VerifyResult:
    """Structural metrics for one Markdown/PDF pair.

    Attributes:
        markdown: Source Markdown file.
        pdf: Generated PDF file.
        markdown_chars: Characters in the Markdown file.
        pdf_exists: Whether the PDF file exists.
        pdf_bytes: PDF size in bytes.
        pdf_valid: Whether the PDF has the ``%PDF`` signature.
        pages: Number of pages.
        pdf_chars: Characters extracted from the PDF.
        orientations: One letter per page, ``P`` (portrait) or ``L``
            (landscape).
        problems: Diagnostics; empty when everything looks fine.
    """

    markdown: Path
    pdf: Path
    markdown_chars: int = 0
    pdf_exists: bool = False
    pdf_bytes: int = 0
    pdf_valid: bool = False
    pages: int = 0
    pdf_chars: int = 0
    orientations: str = ""
    problems: list[str] = field(default_factory=list)

    @property
    def ratio(self) -> float:
        """PDF characters divided by Markdown characters."""
        if self.markdown_chars <= 0:
            return 0.0
        return self.pdf_chars / self.markdown_chars

    @property
    def ok(self) -> bool:
        """Whether no problem was found."""
        return not self.problems


@dataclass(frozen=True)
class VerifyReport:
    """Results of a verification run.

    Attributes:
        results: One entry per Markdown file.
        threshold: Minimum accepted text ratio.
        automatic_threshold: Whether ``threshold`` was derived from the
            batch median.
    """

    results: list[VerifyResult]
    threshold: float
    automatic_threshold: bool

    @property
    def failures(self) -> list[VerifyResult]:
        """Results with at least one problem."""
        return [result for result in self.results if not result.ok]


def inspect_pair(markdown: Path, pdf: Path) -> VerifyResult:
    """Collect the structural metrics of one Markdown/PDF pair.

    Args:
        markdown: Source Markdown file.
        pdf: PDF generated from it.

    Returns:
        The metrics, with ``problems`` filled in for anything broken.
    """
    pymupdf = import_pymupdf()
    result = VerifyResult(markdown=markdown, pdf=pdf)

    try:
        result.markdown_chars = len(read_markdown(markdown).text)
    except (OSError, UnicodeDecodeError):
        result.problems.append("cannot read the Markdown file")
        return result

    if not pdf.is_file():
        result.problems.append("PDF not generated")
        return result

    result.pdf_exists = True
    result.pdf_bytes = pdf.stat().st_size
    if result.pdf_bytes == 0:
        result.problems.append("PDF is empty (0 bytes)")
        return result

    with pdf.open("rb") as handle:
        if handle.read(len(_PDF_MAGIC)) != _PDF_MAGIC:
            result.problems.append("invalid PDF signature (corrupted?)")
            return result
    result.pdf_valid = True

    try:
        with pymupdf.open(str(pdf)) as document:
            result.pages = len(document)
            # Only lengths are kept: the text itself is discarded.
            result.pdf_chars = sum(len(page.get_text()) for page in document)
            result.orientations = "".join(
                "L" if page.rect.width > page.rect.height else "P"
                for page in document
            )
    except Exception as error:  # PyMuPDF raises many exception types
        # Only the exception type and message are kept, never content.
        result.problems.append(
            f"cannot inspect PDF: {type(error).__name__}: {error}"
        )
        return result

    if result.pages == 0:
        result.problems.append("PDF has no pages")
    elif (
        result.pdf_chars == 0
        and result.markdown_chars > MIN_CHARS_FOR_TEXT_CHECK
    ):
        result.problems.append("no extractable text in the PDF")
    return result


def automatic_threshold(ratios: Sequence[float]) -> float:
    """Derive the minimum acceptable text ratio from a batch.

    Args:
        ratios: Ratios of the valid PDFs in the batch.

    Returns:
        ``AUTO_RATIO_FACTOR`` times the median, never below
        ``MIN_AUTO_RATIO``.
    """
    if not ratios:
        return MIN_AUTO_RATIO
    return max(MIN_AUTO_RATIO, median(ratios) * AUTO_RATIO_FACTOR)


def verify_pairs(
    pairs: Sequence[tuple[Path, Path]],
    min_ratio: float | None = None,
) -> VerifyReport:
    """Verify a batch of Markdown/PDF pairs.

    Args:
        pairs: ``(markdown, pdf)`` tuples.
        min_ratio: Minimum text ratio. ``None`` (or ``0``) derives it
            from the batch with :func:`automatic_threshold`.

    Returns:
        The full report.
    """
    results = [inspect_pair(markdown, pdf) for markdown, pdf in pairs]

    automatic = not min_ratio
    if automatic:
        ratios = [r.ratio for r in results if r.pdf_valid and r.ratio > 0]
        threshold = automatic_threshold(ratios)
    else:
        threshold = float(min_ratio or 0.0)

    for result in results:
        if result.pdf_valid and 0 < result.ratio < threshold:
            result.problems.append(
                f"low text ratio ({result.ratio:.2f} < {threshold:.2f})"
            )
    return VerifyReport(results, threshold, automatic)
