"""Allow running the CLI as ``python -m markdown_to_pdf``."""

import sys

from markdown_to_pdf.cli import main

if __name__ == "__main__":
    sys.exit(main())
