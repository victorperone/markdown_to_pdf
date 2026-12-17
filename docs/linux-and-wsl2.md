# Linux & WSL2

`markdown-to-pdf` runs on any modern Linux distribution and on Windows through
[WSL2](https://learn.microsoft.com/windows/wsl/). Native Windows is not supported:
WeasyPrint needs the Pango stack, which is only practical on Linux.

## System packages

WeasyPrint needs **Pango ≥ 1.44**, **HarfBuzz** and **Fontconfig**, plus fonts. The default
stylesheet prefers *DejaVu Sans* and falls back to *Liberation Sans*/*Noto Sans*.

| Distribution | Command |
|---|---|
| Ubuntu 22.04+ / Debian 11+ | `sudo apt install python3-venv libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core` |
| Ubuntu 20.04 | `sudo apt install python3-venv libpango-1.0-0 libpangoft2-1.0-0 fonts-dejavu-core` |
| Fedora | `sudo dnf install python3 pango dejavu-sans-fonts` |
| Arch Linux | `sudo pacman -S python pango ttf-dejavu` |
| openSUSE | `sudo zypper install python3 pango dejavu-fonts` |

### Ubuntu 20.04: getting Python 3.10+

Ubuntu 20.04 ships Python 3.8, which is too old, and the deadsnakes PPA no longer publishes
packages for it. Build a newer Python with [pyenv](https://github.com/pyenv/pyenv) instead. It
compiles CPython against the system libraries, so the result behaves exactly like a distribution
Python:

```bash
# Build dependencies (one time)
sudo apt install build-essential libssl-dev zlib1g-dev libbz2-dev libreadline-dev \
    libsqlite3-dev libffi-dev liblzma-dev libncursesw5-dev tk-dev

git clone https://github.com/pyenv/pyenv.git ~/.pyenv
~/.pyenv/bin/pyenv install 3.12            # compiles the latest 3.12.x (a few minutes)

cd markdown_to_pdf
~/.pyenv/versions/3.12.*/bin/python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[qa]"
```

No shell configuration is needed: the virtual environment remembers which Python created it.
Alternatives are the [Docker image](../README.md#docker) or upgrading to Ubuntu 22.04/24.04,
whose own `python3` is recent enough (20.04 left standard support in April 2025).

On Ubuntu 20.04, WeasyPrint prints a `HarfBuzz-Subset will be required by future versions`
deprecation warning because `libharfbuzz-subset0` is not packaged. It is harmless.

## WSL2

### Setting up

```powershell
# In PowerShell (once)
wsl --install -d Ubuntu-24.04
```

Then, in the Ubuntu terminal, follow the [Quick start](../README.md#quick-start).

### Windows paths

Paths copied from Windows Explorer can be passed as-is. They are translated to their WSL2 mount
point:

```bash
md2pdf convert "C:\Users\me\Documents\notes"            # → /mnt/c/Users/me/Documents/notes
md2pdf convert 'D:\Reports' -o "C:\Users\me\Desktop\PDF"
```

Quotes are required because of the backslashes. Surrounding quotes left over from copy/paste
are stripped. The translation assumes the default automount root `/mnt`.

To open the output folder in Windows Explorer:

```bash
explorer.exe output
```

### Performance

Files under `/mnt/c/...` are accessed through the 9P protocol, which is much slower than the
Linux file system:

- **Keep the project and the `input/`/`output/` folders inside the Linux file system**
  (e.g. `~/markdown_to_pdf`). Windows can still reach them via `\\wsl$\Ubuntu\home\<user>`.
- When the documents must stay on `C:`, the converter already limits itself to 4 workers and
  uses one `stat()` per file for the up-to-date check, to spare the 9P bridge.
- Temporary files are created next to the target PDF, so writing to `/mnt/c` never fails with
  a cross-device rename error (`EXDEV`).

### File locking

Windows PDF viewers lock open files. If a PDF in `/mnt/c/...` is open, its conversion fails
with a hint to close the viewer; the previous PDF stays intact. Run the command again after
closing it.

### Case-insensitive names

NTFS treats `Report.pdf` and `report.pdf` as the same file. `md2pdf convert` detects sources
that would collide (for example `Report.md` and `report.markdown`) and stops before overwriting
anything.

## Line endings

The repository's `.gitattributes` forces LF line endings, so files checked out by Git for
Windows and used inside WSL2 behave the same as on Linux.
