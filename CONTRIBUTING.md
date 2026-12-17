# Contributing

Thanks for your interest in improving **markdown-to-pdf**! This guide explains how to set up a
development environment and what is expected from a pull request.

## Development setup

```bash
git clone https://github.com/victorperone/markdown_to_pdf.git
cd markdown_to_pdf
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

System libraries for WeasyPrint are listed in [docs/linux-and-wsl2.md](docs/linux-and-wsl2.md).
Without them, the integration tests are skipped and everything else still runs.

## Checks

Run these before opening a pull request. CI runs the same commands.

```bash
ruff format .            # format (PEP 8, 79 columns)
ruff check .             # lint: pycodestyle, pyflakes, isort, naming, docstrings...
mypy                     # strict type checking
pytest --cov             # tests with coverage
```

If you change the stylesheet or the renderer, refresh the showcase PDF and the README preview:

```bash
python scripts/render_showcase.py
```

## Code conventions

- **PEP 8** is enforced by Ruff: 79-column code lines, 72-column docstrings and comments.
- **PEP 257 / Google style** docstrings for every public module, class and function.
- **Type hints everywhere**; the code must pass `mypy --strict`.
- **The core never prints.** Functions return result objects; only `cli.py` writes to the
  console.
- **Privacy**: quality checks must never print or store document content, only metrics.
- **Tests**: every bug fix comes with a regression test; new features come with unit tests and,
  when they affect rendering, an integration test.

## Commit messages

Use [Conventional Commits](https://www.conventionalcommits.org/):

```text
feat: add md2pdf watch command
fix(compare): ignore page footers in line similarity
docs: document WSL2 automount roots
```

## Pull requests

1. Create a branch from `main`.
2. Keep the change focused; update the docs and `CHANGELOG.md` (`Unreleased` section).
3. Make sure all checks pass.
4. Describe the motivation and how you tested the change.
