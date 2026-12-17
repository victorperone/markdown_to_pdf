# Architecture

![Architecture diagram](../assets/architecture.svg)

## Module map

The package lives in `src/markdown_to_pdf/` (the *src layout* prevents tests from accidentally
importing the working tree instead of the installed package).

| Module | Responsibility | Depends on |
|---|---|---|
| `cli.py` | Argument parsing, console output, exit codes | everything below |
| `converter.py` | Single-file pipeline, atomic writes, process pool | `renderer`, `encoding`, WeasyPrint (lazy) |
| `renderer.py` | Markdown → HTML, wide-table rule, highlighting, front matter | markdown-it-py, Pygments |
| `encoding.py` | Byte decoding with BOM detection and fallback | – |
| `discovery.py` | File discovery, PDF path mapping, clash detection | – |
| `paths.py` | Default `input/`/`output/` folders, WSL2 path translation | – |
| `verify.py` | Structural PDF checks | PyMuPDF (lazy) |
| `compare.py` | Markdown ↔ PDF content comparison | `renderer`, PyMuPDF (lazy) |
| `reporting.py` | Text tables and statistics for the console | – |
| `deps.py` | Diagnoses missing native libraries and optional packages | – |

Two rules keep the layers testable:

- **The core never prints.** `convert_file`, `inspect_pair` and `compare_pair` return
  dataclasses (`ConversionResult`, `VerifyResult`, `CompareResult`); only `cli.py` formats
  them. Errors become results instead of exceptions, so one bad file never stops a batch.
- **Heavy dependencies are imported lazily.** `renderer.py` does not import WeasyPrint, and
  WeasyPrint/PyMuPDF are only imported when a PDF is actually rendered or inspected. Most of the
  test suite therefore runs without Pango installed.

## Design decisions

### WeasyPrint for typesetting

WeasyPrint implements CSS Paged Media: named pages (`@page landscape`), page counters
(`Page 1 of 9`), table headers repeated on each page, and break control. Styling the PDF is
plain CSS, which users can extend with `--css`. Headless browsers would add a heavy runtime
dependency, and LaTeX-based tools would require a TeX distribution and a different styling
language.

### Wide tables as a token-stream rule

The landscape logic runs as a markdown-it *core rule* (`wrap_wide_tables`) after parsing. At
that point the table structure is known precisely (header cells, nesting, containers), which a
regular expression on the source text could not guarantee (tables in code blocks, tables
without leading pipes). The rule:

1. measures the header row (column count and characters);
2. wraps wide tables in `<div class="landscape">`, pulling an immediately preceding heading in so
   it is not orphaned at the bottom of the previous page;
3. leaves tables inside manual `:::landscape` containers alone and ignores malformed streams.

CSS then does the rest: `.landscape { page: landscape }` selects the named page. WeasyPrint
would keep using that page for the following content, so
`.landscape + :not(.landscape) { break-before: page }` sends the document back to portrait.
Consecutive wide tables share a landscape page.

### Atomic writes in the destination folder

`tempfile.NamedTemporaryFile(dir=target.parent)` followed by `Path.replace()`:

- a crash or Ctrl+C never leaves a half-written PDF behind (the rename is atomic on POSIX);
- the temporary file is on the same file system as the target, so the rename never fails with
  `EXDEV` (WSL2: `/tmp` is ext4 while `/mnt/c` is NTFS through the 9P bridge);
- the short `.tmp_pdf_` prefix avoids `ENAMETOOLONG` on NTFS with long file names.

### Process pool with `forkserver`

PDF rendering is CPU-bound, so batches use a `ProcessPoolExecutor`:

- **Below 4 files** conversion is sequential: starting workers would cost more than it saves.
- **At most 4 workers** (half the CPUs): more workers saturate the WSL2 9P bridge when writing
  to `/mnt/c`.
- **`forkserver` start method**: workers are forked from a clean, single-threaded server.
  Plain `fork()` would copy whatever native state (Pango/Cairo, threads) the parent process
  had, which can deadlock (Python ≥ 3.12 warns about it). The server preloads the converter
  module but *not* WeasyPrint, so each worker initialises its own native libraries.
- Stylesheets are compiled once per worker (`lru_cache`).

### Incremental builds

A PDF is skipped when it is non-empty and its `mtime` is at least the source's. Only one
`stat()` per file is needed, which matters on the slow 9P bridge. `--force` rebuilds
everything, which is needed after changing the stylesheet.

### Encoding detection

`decode_markdown_bytes` reads the bytes once and tries, in order: UTF-32 BOM, UTF-16 BOM, strict
UTF-8 (BOM optional), CP1252. UTF-32 must come first because its little-endian BOM
(`FF FE 00 00`) starts with the UTF-16 one (`FF FE`). CP1252 decoding uses
`errors="replace"` for its five undefined bytes; the resulting U+FFFD characters are then
reported by `md2pdf compare`.

### Privacy-preserving comparison

See [quality-assurance.md](quality-assurance.md#privacy-by-design).

## Data flow of one conversion

```text
convert_file(source, target, options)
 ├─ is_up_to_date(source, target)?            → SKIPPED
 ├─ read_markdown(source)                     → DecodedText(text, encoding)
 ├─ build_html(text, title, options.render)
 │    ├─ get_parser(options)                  (cached per process)
 │    ├─ parser.parse → tokens
 │    │    ├─ core rule: replace_task_checkboxes
 │    │    └─ core rule: wrap_wide_tables
 │    ├─ parse_front_matter(tokens)           → title / author / lang
 │    └─ render tokens + <head> metadata
 ├─ NamedTemporaryFile(dir=target.parent)
 ├─ WeasyPrint HTML(...).write_pdf(tmp, stylesheets)
 ├─ tmp.replace(target)                       → CONVERTED
 └─ any error                                 → FAILED (+ temporary file removed)
```
