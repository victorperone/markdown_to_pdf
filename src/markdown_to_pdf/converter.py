"""Markdown to PDF conversion and batch orchestration.

Each file goes through the same pipeline::

    bytes -> decode -> Markdown -> HTML -> WeasyPrint -> PDF

PDFs are first written to a temporary file **in the destination
folder** and then atomically renamed, so an interrupted run never
leaves a truncated PDF behind.

Batches of four or more files are spread over a small process pool.
"""

from __future__ import annotations

import contextlib
import logging
import multiprocessing
import os
import tempfile
from collections.abc import Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass, field
from enum import Enum
from functools import lru_cache
from importlib import resources
from multiprocessing.context import BaseContext
from pathlib import Path
from typing import TYPE_CHECKING

from markdown_to_pdf.encoding import read_markdown
from markdown_to_pdf.renderer import RenderOptions, build_html, pygments_css

if TYPE_CHECKING:  # pragma: no cover - typing only
    from weasyprint import CSS

# WeasyPrint and fontTools are chatty at INFO level. This must run
# before WeasyPrint is imported, in the main process and in every
# worker process that re-imports this module.
for _logger_name in ("weasyprint", "fontTools"):
    logging.getLogger(_logger_name).setLevel(logging.WARNING)

#: Below this many files, conversion runs sequentially: starting worker
#: processes costs 1-2 s each on WSL2, more than it saves.
PARALLEL_MIN_FILES = 4

#: Upper bound for worker processes. More workers saturate the 9P file
#: bridge that WSL2 uses for ``/mnt/<drive>`` paths.
MAX_WORKERS = 4

#: Prefix of temporary files. Kept short to avoid ``ENAMETOOLONG`` on
#: NTFS when Markdown file names are long.
_TMP_PREFIX = ".tmp_pdf_"


class Status(Enum):
    """Outcome of a single conversion."""

    CONVERTED = "converted"
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass(frozen=True)
class ConversionOptions:
    """Settings for a conversion run.

    Attributes:
        render: Markdown to HTML settings.
        force: Rebuild PDFs even if they look up to date.
        extra_css: Optional stylesheet applied on top of the default.
    """

    render: RenderOptions = field(default_factory=RenderOptions)
    force: bool = False
    extra_css: Path | None = None


@dataclass(frozen=True)
class ConversionJob:
    """A Markdown file and the PDF it should produce."""

    source: Path
    target: Path


@dataclass(frozen=True)
class ConversionResult:
    """Outcome of converting one file.

    Attributes:
        source: Markdown file.
        target: PDF file.
        status: What happened.
        detail: Error description, or a note such as the encoding that
            was used to read a non-UTF-8 file.
        size_bytes: Size of the generated PDF.
    """

    source: Path
    target: Path
    status: Status
    detail: str = ""
    size_bytes: int = 0

    @property
    def ok(self) -> bool:
        """Whether the file is now up to date (converted or skipped)."""
        return self.status is not Status.FAILED


# ── Helpers ──────────────────────────────────────────────────────────


def is_up_to_date(source: Path, target: Path) -> bool:
    """Tell whether ``target`` is a non-empty PDF newer than ``source``.

    Only one ``stat()`` call is made per file, which matters on the
    slow 9P bridge WSL2 uses for Windows drives.

    Args:
        source: Markdown file.
        target: PDF file.

    Returns:
        ``True`` when the conversion can be skipped.
    """
    try:
        target_stat = target.stat()
        source_stat = source.stat()
    except OSError:
        return False
    return (
        target_stat.st_size > 0
        and target_stat.st_mtime >= source_stat.st_mtime
    )


@lru_cache(maxsize=4)
def _stylesheets(extra_css: Path | None) -> tuple[CSS, ...]:
    """Compile the stylesheets once per process.

    Compilation is deliberately lazy: creating WeasyPrint objects
    initialises Pango/Cairo C structures, which must not happen before
    worker processes are forked.

    Args:
        extra_css: Optional user stylesheet.

    Returns:
        The compiled default stylesheet, Pygments rules and, if given,
        the user stylesheet.
    """
    from weasyprint import CSS

    default_css = (
        resources.files("markdown_to_pdf")
        .joinpath("styles/default.css")
        .read_text(encoding="utf-8")
    )
    sheets = [CSS(string=default_css), CSS(string=pygments_css())]
    if extra_css is not None:
        sheets.append(CSS(filename=str(extra_css)))
    return tuple(sheets)


def _default_file_mode() -> int:
    """Permissions a regular new file gets under the current umask.

    Temporary files are created with mode ``0o600``. Without fixing
    the mode, every PDF would end up readable by its owner only. The
    value is not cached because the umask may change at run time.

    Returns:
        ``0o666`` with the umask bits removed (usually ``0o644``).
    """
    umask = os.umask(0)  # reading the umask requires setting it...
    os.umask(umask)  # ...so restore it immediately
    return 0o666 & ~umask


def _write_pdf(
    html: str, base_url: str, target: Path, css: Path | None
) -> None:
    """Render ``html`` into ``target`` with WeasyPrint."""
    from weasyprint import HTML

    HTML(string=html, base_url=base_url).write_pdf(
        target, stylesheets=list(_stylesheets(css))
    )


# ── Single file ──────────────────────────────────────────────────────


def convert_file(
    source: Path,
    target: Path,
    options: ConversionOptions | None = None,
) -> ConversionResult:
    """Convert one Markdown file into a PDF.

    This function never raises: every error is reported through the
    returned :class:`ConversionResult`, which keeps batch runs going.

    Args:
        source: Markdown file.
        target: PDF file to create (parent folders are created).
        options: Conversion settings (defaults when omitted).

    Returns:
        The outcome of the conversion.
    """
    options = options or ConversionOptions()

    def failed(detail: str) -> ConversionResult:
        return ConversionResult(source, target, Status.FAILED, detail)

    if not options.force and is_up_to_date(source, target):
        return ConversionResult(source, target, Status.SKIPPED, "up to date")

    try:
        decoded = read_markdown(source)
    except UnicodeDecodeError as error:
        return failed(f"cannot decode file: {error}")
    except OSError as error:
        return failed(f"cannot read file: {error}")

    try:
        html = build_html(decoded.text, source.stem, options.render)
    except Exception as error:  # parser plugins may raise anything
        return failed(f"cannot render HTML: {error!r}")

    tmp_path: Path | None = None
    step = "create the output folder"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)

        # The temporary file lives in the destination folder: a rename
        # across file systems (/tmp on ext4 -> /mnt/c on NTFS under
        # WSL2) would fail with EXDEV.
        step = "create a temporary file"
        with tempfile.NamedTemporaryFile(
            dir=target.parent,
            prefix=_TMP_PREFIX,
            suffix=".pdf",
            delete=False,
        ) as tmp:
            tmp_path = Path(tmp.name)

        step = "render the PDF"
        # The Markdown file itself is the base URL, so relative image
        # paths resolve against its folder (like in a browser).
        _write_pdf(
            html, source.resolve().as_uri(), tmp_path, options.extra_css
        )

        size = tmp_path.stat().st_size
        if size == 0:
            return failed("WeasyPrint produced an empty PDF")

        step = "write the final PDF"
        # Some mounts (e.g. /mnt/c without metadata) ignore chmod.
        with contextlib.suppress(OSError):
            tmp_path.chmod(_default_file_mode())
        tmp_path.replace(target)  # atomic on POSIX file systems
        tmp_path = None  # moved: nothing left to clean up

    except PermissionError as error:
        hint = (
            " Close the PDF if it is open in a Windows viewer."
            if step == "write the final PDF"
            else f" Check the permissions of {target.parent}."
        )
        return failed(f"cannot {step}: {error.strerror}.{hint}")
    except Exception as error:
        return failed(f"cannot {step}: {error!r}")
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)

    return ConversionResult(
        source,
        target,
        Status.CONVERTED,
        detail=decoded.warning,
        size_bytes=size,
    )


# ── Batches ──────────────────────────────────────────────────────────


def auto_workers(job_count: int, cpu_count: int | None = None) -> int:
    """Pick a sensible number of worker processes.

    Args:
        job_count: Number of files to convert.
        cpu_count: CPUs available (detected when omitted).

    Returns:
        ``1`` (sequential) for small batches, otherwise half of the
        CPUs capped at :data:`MAX_WORKERS` and at ``job_count``.
    """
    if job_count < PARALLEL_MIN_FILES:
        return 1
    cpus = cpu_count if cpu_count is not None else os.cpu_count() or 2
    return max(1, min(job_count, cpus // 2, MAX_WORKERS))


def _convert_job(
    job: ConversionJob, options: ConversionOptions
) -> ConversionResult:
    """Run :func:`convert_file`, turning crashes into failed results."""
    try:
        return convert_file(job.source, job.target, options)
    except Exception as error:  # pragma: no cover - defensive
        return ConversionResult(
            job.source, job.target, Status.FAILED, f"unexpected: {error!r}"
        )


def _pool_context() -> BaseContext:
    """Choose how worker processes are started.

    ``forkserver`` forks workers from a small, single-threaded server
    process. It is nearly as cheap as ``fork`` but safe even when the
    parent already loaded native libraries (Pango, Cairo) or started
    threads, where a plain ``fork`` may deadlock (Python >= 3.12 warns
    about it). Platforms without ``forkserver`` fall back to ``spawn``.

    Returns:
        A multiprocessing context for the process pool.
    """
    if "forkserver" in multiprocessing.get_all_start_methods():
        context = multiprocessing.get_context("forkserver")
        # Pre-import this module (but not WeasyPrint) in the server so
        # that each worker starts warm.
        context.set_forkserver_preload([__name__])
        return context
    return multiprocessing.get_context("spawn")


def convert_many(
    jobs: Sequence[ConversionJob],
    options: ConversionOptions | None = None,
    workers: int | None = None,
) -> Iterator[ConversionResult]:
    """Convert several files, yielding results as soon as they finish.

    Args:
        jobs: Files to convert.
        options: Conversion settings (defaults when omitted).
        workers: Number of processes; ``None`` picks one with
            :func:`auto_workers`, ``1`` forces sequential mode.

    Yields:
        One :class:`ConversionResult` per job. In parallel mode the
        order follows completion, not input order.
    """
    options = options or ConversionOptions()
    if workers is None:
        workers = auto_workers(len(jobs))

    if workers <= 1 or len(jobs) <= 1:
        for job in jobs:
            yield _convert_job(job, options)
        return

    with ProcessPoolExecutor(
        max_workers=workers, mp_context=_pool_context()
    ) as executor:
        futures = {
            executor.submit(_convert_job, job, options): job for job in jobs
        }
        for future in as_completed(futures):
            job = futures[future]
            try:
                yield future.result()
            except Exception as error:  # e.g. a worker was killed
                yield ConversionResult(
                    job.source,
                    job.target,
                    Status.FAILED,
                    f"worker crashed: {error!r}",
                )
