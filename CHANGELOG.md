# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project
adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.0.0] - 2026-12-17

First public release. The three standalone scripts were rewritten as an installable,
typed and tested package with a single `md2pdf` command.

### Added

- `md2pdf` CLI with `convert`, `verify` and `compare` sub-commands, `--version`, and
  documented exit codes (`0`/`1`/`2`/`3`/`130`).
- Default `input/` and `output/` folders at the project root.
- Recursive conversion (`-r`) that mirrors the folder structure, and single-file input.
- Options: `--jobs`, `--css`, `--lang`, `--no-auto-landscape`, `--landscape-min-columns`,
  `--landscape-min-chars`, `--no-hard-breaks`, `--no-highlight`; `compare --max-words`.
- Syntax highlighting of fenced code blocks with Pygments.
- Front matter `title`, `author` and `lang` written to the PDF metadata.
- Task list items rendered as ☑ / ☐ characters.
- `:::landscape` container (`:::paisagem` kept as an alias).
- Up-front diagnosis of missing native libraries, including the Conda `libffi` clash.
- Docker image with a `test` build stage; GitHub Actions CI (Ruff, mypy, pytest on Python
  3.10–3.13, Docker smoke test).
- Documentation: README with diagrams, CLI reference, QA guide, architecture notes,
  Linux/WSL2 guide and troubleshooting.
- Test suite rewritten with pytest: 190+ tests, ~97 % coverage.

### Fixed

- Content following a landscape table stayed on landscape pages; the document now returns to
  portrait.
- Relative image paths did not resolve (no base URL was given to WeasyPrint).
- `compare_md_pdf.py` could not run: it contained two scripts concatenated in one file.
- The tests imported a module path that did not exist.
- `verify` and `compare` read sources as UTF-8 only; they now use the same encoding detection
  as the converter.
- `compare` reported a similarity of 0 for short documents, and very low line similarity for
  any document with tables (PDF extraction splits table rows into cells).
- `compare` missed tables without leading pipes and counted tables inside code blocks; it now
  uses the real Markdown parser.
- Tables split over several PDF pages were counted several times.
- PDFs were not closed when PyMuPDF raised an exception.
- MD5 (rejected on FIPS-enabled systems) replaced by SHA-256 for header fingerprints.
- `verify --min-ratio` values below 0.05 were silently raised to 0.05.
- Generated PDFs were readable by their owner only (mode `0600` inherited from the temporary
  file); they now follow the umask like any new file.
- On PyMuPDF 1.x (the only versions available for Python 3.10), `compare` reported false table
  errors; table checks are now skipped there and reported as `n/a`.
- Parallel conversion used `fork()` in a process that may hold native state and threads;
  it now uses the `forkserver` start method.

### Changed

- All code, messages and documentation are in English. The PDF footer reads `Page X of Y`.
- Conversion no longer prompts for a folder interactively; it defaults to `input/`.
- The stylesheet moved to `styles/default.css`; the last table column is no longer bold.
- Personal paths and document names were removed from the documentation.
