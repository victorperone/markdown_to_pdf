"""markdown-to-pdf: batch Markdown to PDF converter.

The package is split into small, independently testable layers:

* :mod:`~markdown_to_pdf.encoding`  - robust text decoding.
* :mod:`~markdown_to_pdf.renderer`  - Markdown to HTML (markdown-it-py).
* :mod:`~markdown_to_pdf.converter` - HTML to PDF (WeasyPrint) and
  batch orchestration.
* :mod:`~markdown_to_pdf.verify`    - structural PDF integrity checks.
* :mod:`~markdown_to_pdf.compare`   - Markdown vs. PDF content checks.
* :mod:`~markdown_to_pdf.cli`       - the ``md2pdf`` command line.
"""

__version__ = "1.0.0"

__all__ = ["__version__"]
