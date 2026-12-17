<p align="center">
  <img src="assets/banner.svg" alt="markdown-to-pdf: batch Markdown to PDF converter for Linux and WSL2" width="100%">
</p>

<p align="center">
  <a href="https://github.com/victorperone/markdown_to_pdf/actions/workflows/ci.yml"><img src="https://github.com/victorperone/markdown_to_pdf/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-3776AB?logo=python&logoColor=white" alt="Python 3.10 to 3.13">
  <img src="https://img.shields.io/badge/platform-Linux%20%7C%20WSL2-FCC624?logo=linux&logoColor=black" alt="Linux and WSL2">
  <img src="https://img.shields.io/badge/types-mypy%20strict-2A6DB2" alt="mypy strict">
  <a href="https://github.com/astral-sh/ruff"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json" alt="Ruff"></a>
  <img src="https://img.shields.io/badge/docker-ready-2496ED?logo=docker&logoColor=white" alt="Docker ready">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT license"></a>
</p>

<p align="center">
  <b>Put Markdown files in <code>input/</code>, run one command, collect print-ready PDFs in <code>output/</code>.</b><br>
  Wide tables are moved to landscape pages automatically, and two built-in quality checks confirm<br>
  that nothing was lost in the conversion, without ever printing your documents.
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#usage">Usage</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#quality-assurance">Quality assurance</a> ·
  <a href="#development">Development</a> ·
  <a href="docs/">Docs</a>
</p>

---

## Highlights

| | |
|---|---|
| **Batch & incremental** | Converts whole folders, optionally recursively, mirroring sub-folders. Unchanged files are skipped based on modification time. |
| **Automatic landscape tables** | Tables with ≥ 6 columns or long headers get an A4 landscape page, heading included. The document returns to portrait right after. |
| **Rich Markdown** | CommonMark plus tables, strikethrough, task lists, footnotes, definition lists, front matter (written to PDF metadata), Pygments syntax highlighting, images and raw HTML. |
| **Robust input** | Detects UTF-8, UTF-16 and UTF-32 (BOM), with a CP1252 fallback for legacy Windows files. |
| **Safe, parallel output** | Atomic writes (never a half-written PDF), a process pool of up to 4 workers, and detection of name clashes on case-insensitive file systems. |
| **Linux & WSL2 native** | Paste `C:\Users\...` paths straight from Windows Explorer. Temporary files avoid cross-device errors on `/mnt/c`. |
| **Privacy-preserving QA** | `md2pdf verify` and `md2pdf compare` check structure and fidelity using only ratios, counts and hashes. |
| **Engineering quality** | Fully typed (`mypy --strict`), PEP 8 enforced by Ruff, 190+ tests (~97 % coverage), CI on Python 3.10–3.13, Docker image. |

## Preview

<p align="center">
  <img src="assets/showcase-preview.png" alt="Three pages of the generated showcase PDF: typography, syntax highlighting with an image, and a wide table on a landscape page" width="100%">
</p>

<p align="center">
  Generated from <a href="examples/showcase.md"><code>examples/showcase.md</code></a>.
  Full result: <a href="examples/showcase.pdf"><code>examples/showcase.pdf</code></a>
</p>

<p align="center">
  <img src="assets/cli-demo.svg" alt="Terminal session (abridged): md2pdf convert converts three files and skips one, then md2pdf compare reports all files OK" width="680">
</p>

## Quick start

> Works on **native Linux** and on **Windows through WSL2**. Python 3.10+ is required.

**1. Install the system libraries** used by [WeasyPrint](https://weasyprint.org) for text layout:

```bash
# Ubuntu 22.04+ / Debian 11+ (also inside WSL2)
sudo apt update
sudo apt install -y python3-venv libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core

# Ubuntu 20.04: same command without libharfbuzz-subset0 (not packaged there)
```

Ubuntu 20.04 ships Python 3.8: see [how to get Python 3.10+ there](docs/linux-and-wsl2.md#ubuntu-2004-getting-python-310).

Fedora, Arch and openSUSE commands are listed in [docs/linux-and-wsl2.md](docs/linux-and-wsl2.md).

**2. Install the project** in a virtual environment:

```bash
git clone https://github.com/victorperone/markdown_to_pdf.git
cd markdown_to_pdf
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[qa]"          # [qa] adds the verify/compare tools
```

**3. Convert:**

```bash
md2pdf convert examples/showcase.md   # try it: creates output/showcase.pdf
cp ~/my-notes/*.md input/             # then add your own files...
md2pdf convert                        # ...and convert everything in input/
md2pdf verify && md2pdf compare       # optional quality checks
```

> **WSL2 tip:** `explorer.exe output` opens the PDF folder in Windows Explorer.

## Usage

### Folder layout

The repository ships with two working folders. Every command uses them by default, from any working directory:

```text
markdown_to_pdf/
├── input/     ← put your .md / .markdown files here (sub-folders need -r)
└── output/    ← PDFs are written here, with the same names and folder structure
```

Their contents are **git-ignored**: only a `.gitkeep` file is tracked, so your documents never end up in a commit.

### `md2pdf convert`

```bash
md2pdf convert                                   # input/ → output/
md2pdf convert -r                                # include sub-folders
md2pdf convert report.md                         # a single file
md2pdf convert "C:\Users\me\Docs" -o "D:\PDFs"   # WSL2: Windows paths work as-is
md2pdf convert --force --jobs 4                  # rebuild everything with 4 workers
md2pdf convert --css theme.css --lang pt-BR      # custom styling and language
```

| Option | Description |
|---|---|
| `INPUT` | Markdown file or folder. Default: `input/`. |
| `-o, --output DIR` | Destination folder. Default: `output/`. |
| `-r, --recursive` | Also process sub-folders (their structure is mirrored). |
| `-f, --force` | Rebuild PDFs even if they are up to date. |
| `-j, --jobs N` | Worker processes. Default: automatic (sequential below 4 files, at most 4). |
| `--css FILE` | Extra stylesheet applied on top of the [default one](src/markdown_to_pdf/styles/default.css). |
| `--lang TAG` | Document language when the front matter has none. Default: `en`. |
| `--no-auto-landscape` | Keep wide tables in portrait. |
| `--landscape-min-columns N` | Column count that makes a table "wide". Default: `6`. |
| `--landscape-min-chars N` | Header length that makes a table "wide". Default: `85`. |
| `--no-hard-breaks` | Standard CommonMark line breaks (single newlines become spaces). |
| `--no-highlight` | Disable syntax highlighting. |

### `md2pdf verify` and `md2pdf compare`

```bash
md2pdf verify                       # structural integrity of output/*.pdf
md2pdf compare                      # content fidelity Markdown ↔ PDF
md2pdf compare --min-coverage 0.9 --min-similarity 0.8
md2pdf verify docs/ --pdf-dir build/pdf -r
```

See [Quality assurance](#quality-assurance) below and the [full CLI reference](docs/cli-reference.md).

### Exit codes

| Code | Meaning |
|---|---|
| `0` | Success. |
| `1` | At least one file failed to convert, or the checks found problems. |
| `2` | Invalid usage (folder not found, bad option). |
| `3` | Broken environment (missing system libraries or PyMuPDF). |
| `130` | Interrupted with <kbd>Ctrl</kbd>+<kbd>C</kbd>. |

This makes the tool easy to use in scripts and CI pipelines: `md2pdf convert && md2pdf verify`.

## Supported Markdown

| Feature | Syntax | Notes |
|---|---|---|
| Headings, emphasis, links, lists, quotes | CommonMark | Single newlines become line breaks (disable with `--no-hard-breaks`). |
| Tables | GitHub style `\| a \| b \|` | Header row repeats on every page; wide tables go landscape. |
| Strikethrough | `~~text~~` | |
| Task lists | `- [x] done` | Rendered as ☑ / ☐ characters. |
| Footnotes | `text[^1]` … `[^1]: note` | Collected at the end with back-references. |
| Definition lists | `Term` + `: definition` | |
| Front matter | `---` YAML `---` | `title`, `author` and `lang` become PDF metadata. |
| Code blocks | ` ```python ` | Highlighted by Pygments (500+ languages). |
| Images | `![alt](images/chart.svg)` | Paths are relative to the Markdown file. SVG, PNG and JPEG are supported. |
| Landscape section | `:::landscape` … `:::` | Forces any block onto a landscape page. |
| Raw HTML | `<div style="…">` | Passed through, e.g. `<div style="break-before: page"></div>` for a page break. |

## How it works

<p align="center">
  <img src="assets/architecture.svg" alt="Architecture: discover, decode, render HTML, typeset PDF and atomic write, followed by the verify and compare quality checks" width="100%">
</p>

1. **Discover** (`discovery.py`) finds Markdown files, maps each one to its PDF path and refuses to continue if two files would produce the same PDF on a case-insensitive file system (`Report.md` and `report.markdown` → `report.pdf` on NTFS).
2. **Decode** (`encoding.py`) reads the bytes once and picks UTF-32/UTF-16 from the BOM, then strict UTF-8, then CP1252. The UTF-32 check runs first because its BOM starts with the UTF-16 one.
3. **Render HTML** (`renderer.py`) uses [markdown-it-py](https://github.com/executablebooks/markdown-it-py) with plugins. A custom *core rule* rewrites the token stream to wrap wide tables, and Pygments colours code blocks.
4. **Typeset PDF** (`converter.py`) hands the HTML and the [stylesheet](src/markdown_to_pdf/styles/default.css) to WeasyPrint, which supports CSS Paged Media (named pages, page counters, repeated table headers).
5. **Atomic write**: the PDF is written to a temporary file *in the destination folder* and then renamed. A crash never leaves a truncated PDF, and the rename never crosses file systems, which would fail with `EXDEV` when writing to `/mnt/c` under WSL2.

Batches of 4+ files run in a `ProcessPoolExecutor` that uses the **forkserver** start method, so workers never inherit threads or native state (Pango/Cairo) from the parent process. Design decisions are detailed in [docs/architecture.md](docs/architecture.md).

### Automatic landscape detection

<p align="center">
  <img src="assets/landscape-detection.svg" alt="Wide table detection: the Markdown table becomes tokens, the core rule inserts a landscape wrapper, and the PDF shows a landscape page between portrait pages" width="100%">
</p>

## Quality assurance

Large batches (OCR output, exported wikis, generated reports) deserve proof that the PDFs are complete. Both checks read the PDFs with [PyMuPDF](https://pymupdf.readthedocs.io) and **never print document content**, so they are safe to run on confidential material and in CI logs.

| Command | Checks | Flags |
|---|---|---|
| `md2pdf verify` | PDF signature, size, page count, extractable text, page orientation map, **text ratio** (PDF chars ÷ Markdown chars) | Missing, empty or corrupted PDFs, PDFs without text, ratios below 35 % of the batch median |
| `md2pdf compare` | **Line similarity** and **word similarity** (`difflib.SequenceMatcher`), **word coverage**, U+FFFD count, table count and header order (SHA-256) | Truncated or reordered text, missing words, broken characters, lost tables or shuffled columns |

How to read the combination of metrics:

| Lines | Coverage | Encoding | Diagnosis |
|---|---|---|---|
| high | high | 0 | ✅ Faithful conversion |
| low | high | 0 | ⚠️ Text present but out of order |
| high | low | 0 | ⚠️ Words missing (partial truncation) |
| low | low | 0 | ❌ Content missing or heavily rearranged |
| any | any | > 0 | ⚠️ Characters lost (accents, symbols) |

The calibration workflow and all thresholds are described in [docs/quality-assurance.md](docs/quality-assurance.md).

## Docker

No system libraries needed on the host: the image ships Python, Pango and fonts.

```bash
docker build -t markdown-to-pdf .

docker run --rm -u "$(id -u):$(id -g)" \
  -v "$PWD/input:/app/input" -v "$PWD/output:/app/output" \
  markdown-to-pdf                       # = md2pdf convert

docker run --rm -u "$(id -u):$(id -g)" \
  -v "$PWD/input:/app/input" -v "$PWD/output:/app/output" \
  markdown-to-pdf compare               # any md2pdf command works
```

`docker build --target test .` runs the linters and the whole test suite inside the image.

## Project structure

```text
markdown_to_pdf/
├── src/markdown_to_pdf/
│   ├── cli.py            # md2pdf convert | verify | compare (argparse)
│   ├── converter.py      # PDF generation, atomic writes, process pool
│   ├── renderer.py       # markdown-it-py setup, landscape rule, highlighting
│   ├── encoding.py       # BOM / UTF-8 / CP1252 detection
│   ├── discovery.py      # file discovery, PDF path mapping, clash detection
│   ├── paths.py          # default folders, WSL2 path translation
│   ├── verify.py         # structural PDF checks
│   ├── compare.py        # privacy-preserving Markdown ↔ PDF comparison
│   ├── reporting.py      # console tables and statistics
│   ├── deps.py           # environment diagnostics with actionable hints
│   └── styles/default.css
├── tests/                # pytest suite (unit + integration)
├── examples/             # showcase.md and the PDF it produces
├── docs/                 # architecture, CLI reference, QA guide, platform notes
├── assets/               # README images (SVG diagrams, preview)
├── scripts/              # maintenance scripts (regenerate the showcase)
├── input/                # ← your Markdown files
├── output/               # ← generated PDFs
├── Dockerfile
└── pyproject.toml        # packaging, Ruff, mypy and pytest configuration
```

## Development

```bash
pip install -e ".[dev]"

pytest                                  # unit + integration tests
pytest --cov                            # with coverage report
pytest -m "not integration"             # skip real PDF rendering
ruff check . && ruff format --check .   # PEP 8 lint and formatting
mypy                                    # strict type checking
python scripts/render_showcase.py       # refresh examples/showcase.pdf and the preview
```

Integration tests skip themselves when WeasyPrint's native libraries are missing. GitHub Actions runs lint, type checks and the test suite on Python 3.10–3.13, then builds the Docker image and converts the showcase inside it. See [CONTRIBUTING.md](CONTRIBUTING.md) for the conventions.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `WeasyPrint cannot load a native library … libpango` | Install the system libraries from the [Quick start](#quick-start). |
| `undefined symbol: ffi_type_uint32, version LIBFFI_BASE_7.0` | Conda/Miniconda Python clashes with the system GLib. Use a venv built from the system Python ([details](docs/troubleshooting.md#conda--miniconda-libffi-clash)). |
| `permission denied … Close the PDF if it is open in a Windows viewer` | Windows locks open PDFs on `/mnt/c`: close the viewer and run again. |
| Slow conversions on `/mnt/c/...` | Keep the project inside the WSL2 file system (`~/`), see [WSL2 performance](docs/linux-and-wsl2.md#performance). |

More in [docs/troubleshooting.md](docs/troubleshooting.md).

## Roadmap

- [ ] Table of contents and PDF bookmarks generated from headings
- [ ] Mermaid diagrams
- [ ] `md2pdf watch` for live rebuilds while editing
- [ ] Header/footer templates configurable from front matter
- [ ] Publishing to PyPI

## Contributing

Issues and pull requests are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first.

## License

Released under the [MIT License](LICENSE). Note that the optional `[qa]` extra installs PyMuPDF, which is licensed under the AGPL-3.0.

---

<p align="center">
  Built by <a href="https://github.com/victorperone">Victor Perone</a>
</p>
