# Quality assurance

Converting hundreds of documents is easy; proving that every PDF is complete is not.
`md2pdf` ships two complementary checks that answer that question **without exposing
document content**.

| | `md2pdf verify` | `md2pdf compare` |
|---|---|---|
| Question | *Is every PDF a valid, non-empty document?* | *Does every PDF contain the same text as its source?* |
| Speed | Fast (seconds for hundreds of files) | Slower (text alignment + table detection) |
| When | After every conversion | After the first conversion of a batch, or in CI |

Both require the optional `qa` extra: `pip install -e ".[qa]"`.

## Privacy by design

The checks were built for confidential documents (contracts, medical or legal OCR output):

- `SequenceMatcher` compares lines and words but only returns a **ratio** between 0 and 1.
- Word sets are compared by the **size of their intersection**; the words themselves are never shown.
- Table headers are compared through **truncated SHA-256 hashes**, which cannot be reversed.
- Nothing is written to disk and no line of content is printed. Error messages contain only
  exception types, counts and file names.

The test suite enforces this: `tests/test_cli.py` asserts that the document text never appears
in the output of `verify` or `compare`.

## `md2pdf verify`: structural integrity

For each Markdown/PDF pair:

1. The PDF exists, is not empty and starts with the `%PDF` signature.
2. PyMuPDF can open it and it has at least one page.
3. It contains extractable text (when the source has more than 100 characters).
4. Its **text ratio** (`PDF characters ÷ Markdown characters`) is not abnormally low.

The ratio threshold is automatic by default: **35 % of the batch median**, never below 0.05. A
batch with a median ratio of 0.97 therefore flags files below 0.34. Pass `--min-ratio` to set it
explicitly, which helps with very small batches where the median is unreliable.

Typical values:

| Ratio | Interpretation |
|---|---|
| 0.90 – 1.00 | Text preserved (plain prose, OCR output). |
| 0.70 – 0.90 | Normal for documents full of tables or Markdown syntax (`\|`, `#`, `*` count in the denominator). |
| below threshold | Probable failure: truncated PDF, empty render, content not displayed. |

The `Orient.` column shows page orientation (`PPLLP…`), a quick way to confirm that wide
tables were moved to landscape pages.

## `md2pdf compare`: content fidelity

Both sides are normalised identically before comparing:

- **Markdown**: front matter, code fences, image syntax, link targets, footnote markers,
  container markers, table separators, raw HTML tags and emphasis symbols are removed. Code
  *content* is kept because it is visible in the PDF.
- **PDF**: words are regrouped into **visual lines** by vertical position, so a table row
  matches its Markdown line even though PDF extraction returns one cell per line. The
  `Page X of Y` footers are dropped.
- **Both**: case is folded, whitespace collapsed, list bullets (`-`, `1.`, `•`, `☑`) removed and
  lines shorter than 5 characters ignored. Words are runs of 4+ letters or digits in any
  script.

Then five metrics are computed:

| Metric | Detects |
|---|---|
| Line similarity | Text out of order, missing blocks (sensitive to line wrapping) |
| Word similarity | Same, but immune to line wrapping |
| Word coverage | Missing words, regardless of order |
| U+FFFD count | Characters lost during decoding or rendering |
| Table structure | Lost tables, added/removed columns, shuffled columns |

Long tables are split over several pages and their header row is repeated, so the PDF side
merges a table with its continuation on the next page when both have identical headers.

### Reading the metrics together

| Lines | Coverage | Encoding | Diagnosis |
|---|---|---|---|
| high | high | 0 | ✅ Faithful conversion |
| low | high | 0 | ⚠️ Text present but out of order, or sections moved |
| high | low | 0 | ⚠️ Some words missing (partial truncation) |
| low | low | 0 | ❌ Content missing or heavily rearranged |
| any | any | > 0 | ⚠️ Special characters lost (accents, currency signs, symbols) |

## Recommended workflow

```text
┌──────────────────────────────────────────────────────────────┐
│ 1. Convert                                                   │
│    md2pdf convert                                            │
└──────────────────────────────┬───────────────────────────────┘
                               ▼
┌──────────────────────────────────────────────────────────────┐
│ 2. Verify integrity (fast, always)                           │
│    md2pdf verify                                             │
│    → PROBLEM?  md2pdf convert --force, then verify again     │
└──────────────────────────────┬───────────────────────────────┘
                               ▼
┌──────────────────────────────────────────────────────────────┐
│ 3. First comparison of a new kind of documents               │
│    md2pdf compare --min-similarity 0                         │
│    → read the SUMMARY: mean / min / max of each metric       │
└──────────────────────────────┬───────────────────────────────┘
                               ▼
┌──────────────────────────────────────────────────────────────┐
│ 4. Compare with calibrated thresholds                        │
│    md2pdf compare --min-similarity 0.80 --min-coverage 0.85  │
│    → all OK: the PDFs are ready to be shared                 │
└──────────────────────────────────────────────────────────────┘
```

### Calibrating thresholds

Every corpus has its own profile. Run once without a threshold and look at the summary:

```text
  Lines          : mean=0.93  min=0.88  max=0.97
  Words          : mean=0.98  min=0.95  max=1.00
  Coverage       : mean=0.99  min=0.97  max=1.00
```

Then set the thresholds about 10 points below the observed minimum:

```bash
md2pdf compare --min-similarity 0.78 --min-word-similarity 0.85 --min-coverage 0.87
```

Use the same command in CI to catch regressions in the stylesheet or the renderer.

## Limitations

- Similarity metrics are heuristics: heavily styled documents (many inline images, large raw
  HTML blocks) naturally score lower.
- Table detection relies on PyMuPDF's `find_tables()`, which looks for ruling lines and
  backgrounds. Custom stylesheets without borders or header backgrounds may reduce detection.
- Only the first `--max-table-pages` pages are scanned for tables (50 by default).
- Table checks need **PyMuPDF 2.0 or newer**, which requires Python 3.11+. On Python 3.10 pip
  installs PyMuPDF 1.x, whose `find_tables()` splits striped rows into separate one-row tables.
  On those versions `compare` skips the table checks and reports `Tables : n/a`; all other
  metrics still work.
