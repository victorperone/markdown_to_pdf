# Troubleshooting

`md2pdf convert` checks that WeasyPrint can load its native libraries **before** converting
anything. When it cannot, it stops with exit code `3` and an explanation instead of failing
every file.

## WeasyPrint cannot load a native library

```text
ERROR: WeasyPrint cannot load a native library: cannot load library 'libpango-1.0-0' ...
```

The Pango stack is missing. Install the packages for your distribution listed in
[linux-and-wsl2.md](linux-and-wsl2.md#system-packages).

## Conda / Miniconda libffi clash

```text
ERROR: WeasyPrint cannot load a native library: ... libgobject-2.0.so.0:
undefined symbol: ffi_type_uint32, version LIBFFI_BASE_7.0
```

Conda installs its own `libffi` and ships a `libffi.so.7` compatibility link that actually points
to `libffi.so.8`. Because Conda's Python searches its own `lib/` folder first, the system GLib
(`libgobject`) picks up that link and misses the symbols it was built against.

Pick one of these fixes:

1. **Use a virtual environment built from a non-Conda Python** (recommended). Call that
   Python by its full path, because `python3` resolves to Conda while Conda is active:

   ```bash
   rm -rf .venv
   /usr/bin/python3 -m venv .venv      # the system Python, if it is 3.10+
   source .venv/bin/activate
   pip install -e ".[qa]"
   ```

   If the system Python is older (Ubuntu 20.04 ships 3.8), build one with pyenv as described
   in [Ubuntu 20.04: getting Python 3.10+](linux-and-wsl2.md#ubuntu-2004-getting-python-310)
   and use `~/.pyenv/versions/3.12.*/bin/python3` instead.

2. **Install the Pango stack from conda-forge**, so all native libraries come from Conda:

   ```bash
   conda install -c conda-forge pango
   ```

3. **Preload the system libffi** for a single command (quick workaround):

   ```bash
   LD_PRELOAD=/usr/lib/x86_64-linux-gnu/libffi.so.7 md2pdf convert
   ```

4. Use the [Docker image](../README.md#docker).

## `PyMuPDF is required by this command`

`md2pdf verify` and `md2pdf compare` need the optional `qa` extra:

```bash
pip install -e ".[qa]"
```

## Missing or wrong fonts / boxes instead of characters

The default stylesheet uses *DejaVu Sans*. Install `fonts-dejavu-core` (Debian/Ubuntu) or the
equivalent package. For other scripts (CJK, Arabic...), install a font that covers them, such
as `fonts-noto-cjk`, and reference it in a custom stylesheet:

```css
body { font-family: "Noto Sans CJK SC", "DejaVu Sans", sans-serif; }
```

```bash
md2pdf convert --css cjk.css
```

## Images do not appear

Image paths are resolved **relative to the Markdown file**, as in a browser. Check that the
path is correct from the file's folder and that the format is supported (PNG, JPEG, GIF, SVG,
WebP). WeasyPrint logs a warning for images it cannot load.

## `cannot write the final PDF: ... Close the PDF if it is open in a Windows viewer`

The target PDF is open in a Windows application (WSL2 + `/mnt/c`). Close it and run the command
again. The previous version of the PDF is kept intact.

## A PDF is not updated after changing the stylesheet

Up-to-date detection only compares the Markdown and PDF modification times. Rebuild with:

```bash
md2pdf convert --force
```

## `compare` flags a document that looks fine

Similarity metrics are heuristics. Run `md2pdf compare --min-similarity 0` to see the actual
values of your batch, then calibrate the thresholds as described in
[quality-assurance.md](quality-assurance.md#calibrating-thresholds).

## Security note

Raw HTML in Markdown is passed to WeasyPrint, which can load local files and remote URLs
referenced by the document (images, stylesheets, attachments). Only convert Markdown you trust,
or review it first.
