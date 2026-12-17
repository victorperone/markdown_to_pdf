"""Command line interface: ``md2pdf convert | verify | compare``.

Exit codes:

====  ==========================================================
0     Success.
1     At least one file failed (or has problems).
2     Invalid usage (missing folder, bad option...).
3     Broken environment (WeasyPrint libraries, missing PyMuPDF).
130   Interrupted with Ctrl+C.
====  ==========================================================
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from markdown_to_pdf import __version__
from markdown_to_pdf.compare import (
    CompareResult,
    CompareSettings,
    compare_pair,
    table_detection_supported,
)
from markdown_to_pdf.converter import (
    ConversionJob,
    ConversionOptions,
    ConversionResult,
    Status,
    convert_many,
)
from markdown_to_pdf.deps import (
    MissingDependencyError,
    import_pymupdf,
    weasyprint_problem,
)
from markdown_to_pdf.discovery import (
    find_markdown_files,
    find_name_collisions,
    pdf_path_for,
)
from markdown_to_pdf.paths import (
    INPUT_DIR_NAME,
    default_input_dir,
    default_output_dir,
    normalize_path,
)
from markdown_to_pdf.renderer import (
    DEFAULT_MIN_COLUMNS,
    DEFAULT_MIN_HEADER_CHARS,
    RenderOptions,
)
from markdown_to_pdf.reporting import Column, format_table, mean, rule
from markdown_to_pdf.verify import VerifyReport, verify_pairs

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_USAGE = 2
EXIT_ENVIRONMENT = 3
EXIT_INTERRUPTED = 130

_BYTES_PER_MB = 1024 * 1024


class UsageError(Exception):
    """Invalid user input; reported without a traceback."""


# ── Argument parsing ─────────────────────────────────────────────────


def _add_input_argument(parser: argparse.ArgumentParser) -> None:
    """Add the optional positional ``input`` argument."""
    parser.add_argument(
        "input",
        nargs="?",
        help=(
            "Markdown file or folder (default: the project's input/ "
            "folder). Windows paths such as C:\\docs work under WSL2."
        ),
    )
    parser.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        help="also process sub-folders (their structure is mirrored)",
    )


def _add_pdf_dir_argument(parser: argparse.ArgumentParser) -> None:
    """Add ``--pdf-dir`` to the quality-assurance commands."""
    parser.add_argument(
        "--pdf-dir",
        metavar="DIR",
        help="folder with the generated PDFs (default: output/)",
    )


def build_parser() -> argparse.ArgumentParser:
    """Create the argument parser for ``md2pdf``."""
    parser = argparse.ArgumentParser(
        prog="md2pdf",
        description=(
            "Convert Markdown files to styled PDFs and check the results."
        ),
        epilog=(
            "Quick start: put .md files in input/, run 'md2pdf convert' "
            "and collect the PDFs in output/."
        ),
    )
    parser.add_argument(
        "-V", "--version", action="version", version=f"%(prog)s {__version__}"
    )
    commands = parser.add_subparsers(
        dest="command", required=True, metavar="COMMAND"
    )

    # convert ----------------------------------------------------------
    convert = commands.add_parser(
        "convert",
        help="convert Markdown files to PDF",
        description=(
            "Convert Markdown files to PDF. Up-to-date PDFs are skipped "
            "unless --force is given."
        ),
    )
    _add_input_argument(convert)
    convert.add_argument(
        "-o",
        "--output",
        metavar="DIR",
        help="destination folder (default: the project's output/ folder)",
    )
    convert.add_argument(
        "-f",
        "--force",
        action="store_true",
        help="rebuild PDFs even if they are up to date",
    )
    convert.add_argument(
        "-j",
        "--jobs",
        type=int,
        default=0,
        metavar="N",
        help="worker processes (default: automatic; 1 = sequential)",
    )
    convert.add_argument(
        "--css",
        metavar="FILE",
        help="extra stylesheet applied on top of the default one",
    )
    convert.add_argument(
        "--lang",
        default="en",
        help="document language if the front matter has none (default: en)",
    )
    convert.add_argument(
        "--no-auto-landscape",
        action="store_true",
        help="do not rotate wide tables to landscape pages",
    )
    convert.add_argument(
        "--landscape-min-columns",
        type=int,
        default=DEFAULT_MIN_COLUMNS,
        metavar="N",
        help=(
            f"columns that make a table wide (default: {DEFAULT_MIN_COLUMNS})"
        ),
    )
    convert.add_argument(
        "--landscape-min-chars",
        type=int,
        default=DEFAULT_MIN_HEADER_CHARS,
        metavar="N",
        help=(
            "header characters that make a table wide "
            f"(default: {DEFAULT_MIN_HEADER_CHARS})"
        ),
    )
    convert.add_argument(
        "--no-hard-breaks",
        action="store_true",
        help="treat single newlines as spaces (standard CommonMark)",
    )
    convert.add_argument(
        "--no-highlight",
        action="store_true",
        help="disable syntax highlighting of code blocks",
    )
    convert.set_defaults(handler=run_convert)

    # verify -----------------------------------------------------------
    verify = commands.add_parser(
        "verify",
        help="check the integrity of generated PDFs (no content shown)",
        description=(
            "Check that every Markdown file has a valid, non-empty PDF "
            "with extractable text. Only structural metrics are shown."
        ),
    )
    _add_input_argument(verify)
    _add_pdf_dir_argument(verify)
    verify.add_argument(
        "--min-ratio",
        type=float,
        default=0.0,
        metavar="R",
        help=(
            "minimum PDF/Markdown character ratio "
            "(default: 0 = derived from the batch median)"
        ),
    )
    verify.set_defaults(handler=run_verify)

    # compare ----------------------------------------------------------
    defaults = CompareSettings()
    compare = commands.add_parser(
        "compare",
        help="compare Markdown and PDF text/tables (no content shown)",
        description=(
            "Compare each Markdown file with its PDF using similarity "
            "ratios, word coverage and anonymised table headers."
        ),
    )
    _add_input_argument(compare)
    _add_pdf_dir_argument(compare)
    compare.add_argument(
        "--min-coverage",
        type=float,
        default=defaults.min_coverage,
        metavar="R",
        help=f"minimum word coverage (default: {defaults.min_coverage})",
    )
    compare.add_argument(
        "--min-similarity",
        type=float,
        default=defaults.min_similarity,
        metavar="R",
        help=(f"minimum line similarity (default: {defaults.min_similarity})"),
    )
    compare.add_argument(
        "--min-word-similarity",
        type=float,
        default=defaults.min_word_similarity,
        metavar="R",
        help="minimum word similarity (default: 0 = not checked)",
    )
    compare.add_argument(
        "--max-lines",
        type=int,
        default=defaults.max_lines,
        metavar="N",
        help=(
            f"lines compared per file (default: {defaults.max_lines}; 0 = all)"
        ),
    )
    compare.add_argument(
        "--max-words",
        type=int,
        default=defaults.max_words,
        metavar="N",
        help=(
            f"words compared per file (default: {defaults.max_words}; 0 = all)"
        ),
    )
    compare.add_argument(
        "--max-table-pages",
        type=int,
        default=defaults.max_table_pages,
        metavar="N",
        help=(
            "PDF pages scanned for tables "
            f"(default: {defaults.max_table_pages}; 0 = all)"
        ),
    )
    compare.add_argument(
        "--no-tables",
        action="store_true",
        help="skip the table structure comparison (faster)",
    )
    compare.set_defaults(handler=run_compare)
    return parser


# ── Shared helpers ───────────────────────────────────────────────────


def _resolve_input(raw: str | None) -> Path:
    """Resolve and validate the ``input`` argument."""
    path = normalize_path(raw) if raw else default_input_dir()
    if not path.exists():
        hint = (
            f" Create it and put your Markdown files in {INPUT_DIR_NAME}/."
            if raw is None
            else ""
        )
        raise UsageError(f"input not found: {path}.{hint}")
    return path


def _resolve_dir(raw: str | None, default: Path, *, must_exist: bool) -> Path:
    """Resolve a folder option, falling back to ``default``."""
    path = normalize_path(raw) if raw else default
    if must_exist and not path.is_dir():
        raise UsageError(f"folder not found: {path}")
    return path


def _display(path: Path, root: Path) -> str:
    """Show ``path`` relative to ``root`` when possible."""
    base = root.parent if root.is_file() else root
    try:
        return str(path.relative_to(base))
    except ValueError:
        return str(path)


def _pairs(
    source: Path, pdf_dir: Path, recursive: bool
) -> list[tuple[Path, Path]]:
    """Match Markdown files with the PDFs they should have produced."""
    files = find_markdown_files(source, recursive=recursive, exclude=pdf_dir)
    return [(md, pdf_path_for(md, source, pdf_dir)) for md in files]


def _print_problems(items: Sequence[tuple[str, Sequence[str]]]) -> None:
    """Print the ``FILES WITH PROBLEMS`` section."""
    print("\nFILES WITH PROBLEMS:")
    for name, problems in items:
        print(f"\n  {name}")
        for problem in problems:
            print(f"    -> {problem}")


# ── convert ──────────────────────────────────────────────────────────


def _result_line(result: ConversionResult, source: Path, output: Path) -> str:
    """Format one conversion result for the console."""
    name = _display(result.target, output)
    if result.status is Status.CONVERTED:
        size = result.size_bytes / _BYTES_PER_MB
        note = f" [{result.detail}]" if result.detail else ""
        return f"  OK    {name} ({size:.2f} MB){note}"
    if result.status is Status.SKIPPED:
        return f"  SKIP  {name} (up to date)"
    return f"  FAIL  {_display(result.source, source)}: {result.detail}"


def run_convert(args: argparse.Namespace) -> int:
    """Handle ``md2pdf convert``."""
    source = _resolve_input(args.input)
    output = _resolve_dir(args.output, default_output_dir(), must_exist=False)
    extra_css = normalize_path(args.css) if args.css else None
    if extra_css is not None and not extra_css.is_file():
        raise UsageError(f"stylesheet not found: {extra_css}")
    if args.jobs < 0:
        raise UsageError("--jobs must be 0 (automatic) or a positive number")

    files = find_markdown_files(
        source, recursive=args.recursive, exclude=output
    )
    print(f"Input            : {source}")
    print(f"Output           : {output}")
    print(f"Markdown files   : {len(files)}")
    if not files:
        print("\nNo Markdown files found (.md / .markdown).")
        return EXIT_OK

    jobs = [
        ConversionJob(md, pdf_path_for(md, source, output)) for md in files
    ]
    collisions = find_name_collisions(job.target for job in jobs)
    if collisions:
        print("\nERROR: these files would overwrite each other's PDF:")
        for group in collisions:
            print("  " + ", ".join(_display(p, output) for p in group))
        print("Rename them before converting.")
        return EXIT_FAILURE

    problem = weasyprint_problem()
    if problem:
        print(f"\nERROR: {problem}", file=sys.stderr)
        return EXIT_ENVIRONMENT

    options = ConversionOptions(
        render=RenderOptions(
            hard_breaks=not args.no_hard_breaks,
            auto_landscape=not args.no_auto_landscape,
            min_columns=args.landscape_min_columns,
            min_header_chars=args.landscape_min_chars,
            highlight_code=not args.no_highlight,
            lang=args.lang,
        ),
        force=args.force,
        extra_css=extra_css,
    )

    print()
    started = time.perf_counter()
    counts = dict.fromkeys(Status, 0)
    for result in convert_many(jobs, options, workers=args.jobs or None):
        counts[result.status] += 1
        print(_result_line(result, source, output), flush=True)
    elapsed = time.perf_counter() - started

    print(
        f"\n{rule()}\n"
        "CONVERSION FINISHED\n"
        f"  Total     : {len(jobs)}\n"
        f"  Converted : {counts[Status.CONVERTED]}\n"
        f"  Skipped   : {counts[Status.SKIPPED]}\n"
        f"  Failed    : {counts[Status.FAILED]}\n"
        f"  Elapsed   : {elapsed:.1f} s\n"
        f"  PDFs in   : {output}\n"
        f"{rule()}"
    )
    return EXIT_FAILURE if counts[Status.FAILED] else EXIT_OK


# ── verify ───────────────────────────────────────────────────────────

_ORIENTATION_WIDTH = 10


def _verify_rows(report: VerifyReport, source: Path) -> list[list[str]]:
    """Build the table rows of ``md2pdf verify``."""
    rows = []
    for result in report.results:
        orientations = result.orientations
        if len(orientations) > _ORIENTATION_WIDTH:
            orientations = orientations[: _ORIENTATION_WIDTH - 1] + "+"
        rows.append(
            [
                _display(result.markdown, source),
                f"{result.markdown_chars / 1000:.1f}k",
                str(result.pages),
                f"{result.pdf_chars / 1000:.1f}k",
                f"{result.ratio:.2f}",
                orientations,
                "OK" if result.ok else "PROBLEM",
            ]
        )
    return rows


def run_verify(args: argparse.Namespace) -> int:
    """Handle ``md2pdf verify``."""
    source = _resolve_input(args.input)
    pdf_dir = _resolve_dir(args.pdf_dir, default_output_dir(), must_exist=True)
    import_pymupdf()  # fail early with an installation hint

    pairs = _pairs(source, pdf_dir, args.recursive)
    if not pairs:
        print("No Markdown files found (.md / .markdown).")
        return EXIT_OK

    print(f"Verifying {len(pairs)} file(s)...\n")
    report = verify_pairs(pairs, args.min_ratio or None)

    columns = [
        Column("File"),
        Column("MD chars", ">"),
        Column("Pages", ">"),
        Column("PDF chars", ">"),
        Column("Ratio", ">"),
        Column("Orient.", ">"),
        Column("Status"),
    ]
    print("\n".join(format_table(columns, _verify_rows(report, source))))

    ratios = [r.ratio for r in report.results if r.pdf_valid and r.ratio > 0]
    mode = "automatic" if report.automatic_threshold else "--min-ratio"
    print(f"\n{rule()}\nSUMMARY")
    print(f"  Total          : {len(report.results)}")
    print(f"  OK             : {len(report.results) - len(report.failures)}")
    print(f"  With problems  : {len(report.failures)}")
    if ratios:
        print(
            f"  Ratio          : mean={mean(ratios):.2f}  "
            f"min={min(ratios):.2f}  max={max(ratios):.2f}"
        )
    print(f"  Min. ratio     : {report.threshold:.2f} ({mode})")
    print("  Orient.        : P = portrait, L = landscape, + = more pages")
    print(rule())

    if report.failures:
        _print_problems(
            [
                (_display(r.markdown, source), r.problems)
                for r in report.failures
            ]
        )
        return EXIT_FAILURE
    print("\nAll PDFs passed the integrity checks.")
    return EXIT_OK


# ── compare ──────────────────────────────────────────────────────────


def _compare_rows(
    results: Sequence[CompareResult], source: Path
) -> list[list[str]]:
    """Build the table rows of ``md2pdf compare``."""
    return [
        [
            _display(result.markdown, source),
            f"{result.line_similarity:.2f}",
            f"{result.word_similarity:.2f}",
            f"{result.coverage:.2f}",
            str(result.encoding_errors),
            result.tables_summary,
            "OK" if result.ok else "PROBLEM",
        ]
        for result in results
    ]


def _print_metric(label: str, values: Sequence[float]) -> None:
    """Print mean/min/max of a metric when values exist."""
    if values:
        print(
            f"  {label:<15}: mean={mean(values):.2f}  "
            f"min={min(values):.2f}  max={max(values):.2f}"
        )


def run_compare(args: argparse.Namespace) -> int:
    """Handle ``md2pdf compare``."""
    source = _resolve_input(args.input)
    pdf_dir = _resolve_dir(args.pdf_dir, default_output_dir(), must_exist=True)
    import_pymupdf()  # fail early with an installation hint

    settings = CompareSettings(
        min_coverage=args.min_coverage,
        min_similarity=args.min_similarity,
        min_word_similarity=args.min_word_similarity,
        max_lines=args.max_lines,
        max_words=args.max_words,
        max_table_pages=args.max_table_pages,
        check_tables=not args.no_tables,
    )

    pairs = _pairs(source, pdf_dir, args.recursive)
    if not pairs:
        print("No Markdown files found (.md / .markdown).")
        return EXIT_OK

    print(f"Comparing {len(pairs)} file(s)...\n")
    show_progress = sys.stderr.isatty()
    results = []
    for number, (markdown, pdf) in enumerate(pairs, start=1):
        if show_progress:
            print(
                f"  [{number}/{len(pairs)}] {markdown.name}"[:79],
                end="\r",
                file=sys.stderr,
                flush=True,
            )
        results.append(compare_pair(markdown, pdf, settings))
    if show_progress:
        print(" " * 79, end="\r", file=sys.stderr, flush=True)

    columns = [
        Column("File"),
        Column("Lines", ">"),
        Column("Words", ">"),
        Column("Coverage", ">"),
        Column("Encoding", ">"),
        Column("Tables", ">"),
        Column("Status"),
    ]
    print("\n".join(format_table(columns, _compare_rows(results, source))))

    failures = [result for result in results if not result.ok]
    print(f"\n{rule()}\nSUMMARY")
    print(f"  Total          : {len(results)}")
    print(f"  OK             : {len(results) - len(failures)}")
    print(f"  With problems  : {len(failures)}")
    _print_metric("Lines", [r.line_similarity for r in results if r.analysed])
    _print_metric("Words", [r.word_similarity for r in results if r.analysed])
    _print_metric("Coverage", [r.coverage for r in results if r.analysed])
    if settings.check_tables and not table_detection_supported():
        print(
            "  Tables         : n/a, table checks need PyMuPDF 2.0+ "
            "(Python 3.11+)"
        )
    print(
        f"  Thresholds     : lines>={settings.min_similarity:.2f}  "
        f"words>={settings.min_word_similarity:.2f}  "
        f"coverage>={settings.min_coverage:.2f}"
    )
    print(rule())

    if failures:
        _print_problems(
            [(_display(r.markdown, source), r.problems) for r in failures]
        )
        return EXIT_FAILURE
    print("\nNo anomalies detected.")
    return EXIT_OK


# ── Entry point ──────────────────────────────────────────────────────


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ``md2pdf`` command.

    Args:
        argv: Arguments (defaults to ``sys.argv[1:]``).

    Returns:
        The process exit code.
    """
    # File names may contain any character: never crash on a terminal
    # with a limited encoding.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

    args = build_parser().parse_args(argv)
    try:
        return int(args.handler(args))
    except UsageError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return EXIT_USAGE
    except MissingDependencyError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return EXIT_ENVIRONMENT
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return EXIT_INTERRUPTED


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
