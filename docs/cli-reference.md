# CLI reference

`md2pdf` has three sub-commands. Run `md2pdf COMMAND --help` for the built-in help.

```text
md2pdf [-h] [-V] COMMAND ...

  convert   convert Markdown files to PDF
  verify    check the integrity of generated PDFs (no content shown)
  compare   compare Markdown and PDF text/tables (no content shown)
```

The package can also be run as a module: `python -m markdown_to_pdf convert`.

## Default folders

| Folder | Role |
|---|---|
| `input/` | Where Markdown files (`.md`, `.markdown`) are read from. |
| `output/` | Where PDFs are written (and where `verify`/`compare` look for them). |

When the package is installed from a source checkout (`pip install -e .`), both folders are
resolved relative to the repository root, whatever the current directory is. In other installs
(e.g. the Docker image) they are resolved relative to the current working directory.

Hidden files and folders (names starting with `.`) are ignored. When the output folder lives
inside the input folder, it is skipped during recursive discovery.

---

## `md2pdf convert`

```text
md2pdf convert [INPUT] [-o DIR] [-r] [-f] [-j N] [--css FILE] [--lang TAG]
               [--no-auto-landscape] [--landscape-min-columns N]
               [--landscape-min-chars N] [--no-hard-breaks] [--no-highlight]
```

| Argument | Default | Description |
|---|---|---|
| `INPUT` | `input/` | A Markdown file or a folder. Windows paths (`C:\...`) are translated to `/mnt/c/...` on Linux/WSL2. Quotes and `~` are handled. |
| `-o`, `--output DIR` | `output/` | Destination folder, created if needed. |
| `-r`, `--recursive` | off | Process sub-folders. `input/a/b.md` becomes `output/a/b.pdf`. |
| `-f`, `--force` | off | Rebuild every PDF. Without it, a PDF is skipped when it is non-empty and at least as recent as its source. |
| `-j`, `--jobs N` | `0` (auto) | Worker processes. Auto mode is sequential below 4 files, then uses half of the CPUs (at most 4). `1` forces sequential mode. |
| `--css FILE` | none | Stylesheet applied after the default one, so it only needs the rules you want to change. |
| `--lang TAG` | `en` | `<html lang>` (hyphenation and accessibility) unless the front matter sets `lang`. |
| `--no-auto-landscape` | off | Never rotate wide tables automatically (`:::landscape` still works). |
| `--landscape-min-columns N` | `6` | A table with at least `N` columns is wide. |
| `--landscape-min-chars N` | `85` | A table whose header row has at least `N` characters is wide. |
| `--no-hard-breaks` | off | Standard CommonMark: single newlines are spaces. By default they are line breaks, which keeps the layout of OCR output and plain-text notes. |
| `--no-highlight` | off | Do not colour code blocks. |

### Console output

```text
Input            : /home/me/markdown_to_pdf/input
Output           : /home/me/markdown_to_pdf/output
Markdown files   : 3

  OK    report.pdf (0.04 MB)
  OK    legacy.pdf (0.01 MB) [read as CP1252]
  SKIP  notes.pdf (up to date)

======================================================================
CONVERSION FINISHED
  Total     : 3
  Converted : 2
  Skipped   : 1
  Failed    : 0
  Elapsed   : 0.9 s
  PDFs in   : /home/me/markdown_to_pdf/output
======================================================================
```

| Line | Meaning |
|---|---|
| `OK    name.pdf (size)` | Converted. A note in brackets reports a non-UTF-8 source encoding. |
| `SKIP  name.pdf (up to date)` | The PDF is newer than its source; nothing to do. |
| `FAIL  name.md: cannot read file: …` | The Markdown file is missing or unreadable. |
| `FAIL  name.md: cannot decode file: …` | A UTF-16/UTF-32 BOM was found but the content is invalid. |
| `FAIL  name.md: cannot render HTML: …` | A Markdown plugin failed on unusual input. |
| `FAIL  name.md: cannot render the PDF: …` | WeasyPrint raised an error (invalid CSS, broken image…). |
| `FAIL  name.md: WeasyPrint produced an empty PDF` | The rendered file had 0 bytes; nothing was written. |
| `FAIL  name.md: cannot write the final PDF: … Close the PDF…` | The PDF is locked by a Windows viewer (WSL2 + `/mnt/c`). |
| `ERROR: these files would overwrite each other's PDF` | Two sources map to the same PDF on a case-insensitive file system. Rename one. |

In parallel mode, lines appear in completion order.

---

## `md2pdf verify`

```text
md2pdf verify [INPUT] [-r] [--pdf-dir DIR] [--min-ratio R]
```

| Argument | Default | Description |
|---|---|---|
| `INPUT` | `input/` | Markdown file or folder whose PDFs are checked. |
| `-r`, `--recursive` | off | Include sub-folders. |
| `--pdf-dir DIR` | `output/` | Where the PDFs are. |
| `--min-ratio R` | `0` (auto) | Minimum *PDF characters ÷ Markdown characters*. Auto = 35 % of the batch median, never below 0.05. |

### Columns

| Column | Meaning |
|---|---|
| `MD chars` | Size of the Markdown source, in thousands of characters. |
| `Pages` | Page count of the PDF. |
| `PDF chars` | Characters extracted from the PDF, in thousands. |
| `Ratio` | `PDF chars / MD chars`. Markdown syntax inflates the denominator, so values around 0.7–1.0 are normal. |
| `Orient.` | One letter per page: `P` portrait, `L` landscape. `+` means more pages than shown. |
| `Status` | `OK` or `PROBLEM`. |

### Problems reported

| Message | Likely cause |
|---|---|
| `PDF not generated` | The conversion failed or was never run. |
| `PDF is empty (0 bytes)` | Interrupted write by another tool. |
| `invalid PDF signature (corrupted?)` | The file is not a PDF. |
| `cannot inspect PDF: …` | PyMuPDF could not parse the file. |
| `PDF has no pages` / `no extractable text in the PDF` | Rendering produced an empty document. |
| `low text ratio (x < y)` | Content is likely missing compared to the rest of the batch. |

---

## `md2pdf compare`

```text
md2pdf compare [INPUT] [-r] [--pdf-dir DIR] [--min-coverage R]
               [--min-similarity R] [--min-word-similarity R]
               [--max-lines N] [--max-words N] [--max-table-pages N]
               [--no-tables]
```

| Argument | Default | Description |
|---|---|---|
| `INPUT`, `-r`, `--pdf-dir` | | Same as `verify`. |
| `--min-coverage R` | `0.80` | Minimum share of the unique Markdown words found in the PDF. |
| `--min-similarity R` | `0.75` | Minimum line similarity. Use `0` to see the distribution without flagging anything. |
| `--min-word-similarity R` | `0` (off) | Minimum word-sequence similarity. `0.80` is a good start for strict checks. |
| `--max-lines N` | `2000` | Lines compared per file (`0` = all). Limits time and memory on huge files. |
| `--max-words N` | `20000` | Words compared per file (`0` = all). |
| `--max-table-pages N` | `50` | PDF pages scanned for tables (`0` = all). |
| `--no-tables` | off | Skip the table comparison (faster). |

### Columns

| Column | Measures | Sensitive to order |
|---|---|---|
| `Lines` | `SequenceMatcher` ratio over normalised lines | Yes |
| `Words` | `SequenceMatcher` ratio over the word sequence (ignores line wrapping) | Yes |
| `Coverage` | `\|md words ∩ pdf words\| / \|md words\|` | No |
| `Encoding` | Number of U+FFFD replacement characters in the PDF | – |
| `Tables` | `detected in PDF / defined in Markdown`, `none`, `skipped` or `n/a` | – |

### Problems reported

| Message | Likely cause |
|---|---|
| `low line similarity (x < y)` | Text out of order, a moved section, or truncated content. |
| `low word similarity (x < y)` | Words missing or reordered. |
| `low word coverage (x < y)` | Words of the Markdown are absent from the PDF. |
| `N broken character(s) in the PDF` | Characters that could not be decoded or rendered. |
| `table count differs: md=N pdf=M` | Tables lost or split unexpectedly. |
| `table N: X columns in md, Y in pdf` | Columns added or dropped. |
| `table N: columns in the wrong order` | Same headers in a different order (checked through hashes). |
| `table N: header contents changed` | Header labels differ. |

---

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Success. |
| `1` | At least one file failed (`convert`) or has problems (`verify`, `compare`), or a name clash was found. |
| `2` | Invalid usage: input or PDF folder not found, missing stylesheet, bad option. |
| `3` | Broken environment: WeasyPrint's native libraries cannot be loaded, or PyMuPDF is missing. |
| `130` | Interrupted with Ctrl+C. |
