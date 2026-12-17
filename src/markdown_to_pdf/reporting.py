"""Plain-text tables and summaries for the CLI."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

#: Width of the ``====`` separator lines.
RULE_WIDTH = 70


@dataclass(frozen=True)
class Column:
    """A column of a text table.

    Attributes:
        header: Column title.
        align: ``"<"`` (left) or ``">"`` (right).
    """

    header: str
    align: str = "<"


def format_table(
    columns: Sequence[Column], rows: Sequence[Sequence[str]]
) -> list[str]:
    """Lay out rows of strings as an aligned text table.

    Args:
        columns: Column definitions.
        rows: Cell values; each row has one value per column.

    Returns:
        Header line, separator line and one line per row.
    """
    widths = [len(column.header) for column in columns]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def line(cells: Sequence[str]) -> str:
        return "  ".join(
            f"{cell:{column.align}{width}}"
            for cell, column, width in zip(cells, columns, widths, strict=True)
        ).rstrip()

    header = line([column.header for column in columns])
    return [header, "-" * len(header), *(line(row) for row in rows)]


def rule(char: str = "=") -> str:
    """Return a horizontal separator line."""
    return char * RULE_WIDTH


def mean(values: Sequence[float]) -> float:
    """Arithmetic mean (``0.0`` for an empty sequence)."""
    return sum(values) / len(values) if values else 0.0


def median(values: Sequence[float]) -> float:
    """Median (``0.0`` for an empty sequence)."""
    ordered = sorted(values)
    count = len(ordered)
    if count == 0:
        return 0.0
    middle = count // 2
    if count % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2
