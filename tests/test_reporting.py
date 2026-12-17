"""Tests for :mod:`markdown_to_pdf.reporting`."""

from __future__ import annotations

import pytest

from markdown_to_pdf.reporting import Column, format_table, mean, median


def test_format_table_aligns_columns() -> None:
    lines = format_table(
        [Column("Name"), Column("Value", ">")],
        [["alpha", "1"], ["b", "1000"]],
    )
    assert lines == [
        "Name   Value",
        "------------",
        "alpha      1",
        "b       1000",
    ]


def test_format_table_without_rows() -> None:
    assert format_table([Column("A")], []) == ["A", "-"]


@pytest.mark.parametrize(
    ("values", "expected"),
    [([], 0.0), ([3.0], 3.0), ([3.0, 1.0, 2.0], 2.0), ([4, 1, 3, 2], 2.5)],
)
def test_median(values: list[float], expected: float) -> None:
    assert median(values) == expected


def test_mean() -> None:
    assert mean([]) == 0.0
    assert mean([1.0, 2.0, 3.0]) == 2.0
