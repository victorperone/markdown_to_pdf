"""Tests for the wide table detection rule (:func:`wrap_wide_tables`).

The rule works on markdown-it token streams, so these tests build the
streams by hand and need neither WeasyPrint nor a real document.
"""

from __future__ import annotations

from markdown_it.token import Token

from markdown_to_pdf.renderer import (
    DEFAULT_MIN_COLUMNS,
    DEFAULT_MIN_HEADER_CHARS,
    build_html,
    wrap_wide_tables,
)

# ── Helpers ──────────────────────────────────────────────────────────


def _tok(
    type_: str, tag: str = "", nesting: int = 0, content: str = ""
) -> Token:
    token = Token(type_, tag, nesting)
    token.content = content
    return token


def _table(columns: int, chars_per_column: int = 3) -> list[Token]:
    """Minimal token stream for a table with one header and one row."""
    tokens = [
        _tok("table_open", "table", 1),
        _tok("thead_open", "thead", 1),
        _tok("tr_open", "tr", 1),
    ]
    for _ in range(columns):
        tokens += [
            _tok("th_open", "th", 1),
            _tok("inline", content="x" * chars_per_column),
            _tok("th_close", "th", -1),
        ]
    tokens += [
        _tok("tr_close", "tr", -1),
        _tok("thead_close", "thead", -1),
        _tok("tbody_open", "tbody", 1),
        _tok("tr_open", "tr", 1),
        _tok("td_open", "td", 1),
        _tok("inline", content="data"),
        _tok("td_close", "td", -1),
        _tok("tr_close", "tr", -1),
        _tok("tbody_close", "tbody", -1),
        _tok("table_close", "table", -1),
    ]
    return tokens


def _heading(tag: str, text: str) -> list[Token]:
    return [
        _tok("heading_open", tag, 1),
        _tok("inline", content=text),
        _tok("heading_close", tag, -1),
    ]


def _paragraph(text: str) -> list[Token]:
    return [
        _tok("paragraph_open", "p", 1),
        _tok("inline", content=text),
        _tok("paragraph_close", "p", -1),
    ]


def _opening(tokens: list[Token]) -> list[int]:
    return [
        i
        for i, t in enumerate(tokens)
        if t.type == "html_block" and 'class="landscape"' in t.content
    ]


def _closing(tokens: list[Token]) -> list[int]:
    return [
        i
        for i, t in enumerate(tokens)
        if t.type == "html_block" and t.content == "</div>\n"
    ]


def _index(tokens: list[Token], type_: str, tag: str | None = None) -> int:
    return next(
        i
        for i, t in enumerate(tokens)
        if t.type == type_ and (tag is None or t.tag == tag)
    )


# ── Thresholds ───────────────────────────────────────────────────────


def test_narrow_table_is_not_wrapped() -> None:
    tokens = _table(columns=3, chars_per_column=5)
    wrap_wide_tables(tokens)
    assert _opening(tokens) == []


def test_exactly_min_columns_is_wrapped() -> None:
    tokens = _table(columns=DEFAULT_MIN_COLUMNS)
    wrap_wide_tables(tokens)
    assert len(_opening(tokens)) == 1


def test_one_column_below_threshold_is_not_wrapped() -> None:
    tokens = _table(columns=DEFAULT_MIN_COLUMNS - 1)
    wrap_wide_tables(tokens)
    assert _opening(tokens) == []


def test_long_header_is_wrapped() -> None:
    """5 columns x 18 chars = 90 header chars >= 85."""
    tokens = _table(columns=5, chars_per_column=18)
    wrap_wide_tables(tokens)
    assert len(_opening(tokens)) == 1


def test_exactly_min_header_chars_is_wrapped() -> None:
    """5 x 17 = 85 chars, exactly the threshold."""
    tokens = _table(columns=5, chars_per_column=DEFAULT_MIN_HEADER_CHARS // 5)
    wrap_wide_tables(tokens)
    assert len(_opening(tokens)) == 1


def test_one_char_below_header_threshold_is_not_wrapped() -> None:
    """4 x 21 = 84 chars and 4 columns: neither threshold is met."""
    tokens = _table(columns=4, chars_per_column=21)
    wrap_wide_tables(tokens)
    assert _opening(tokens) == []


def test_custom_thresholds() -> None:
    tokens = _table(columns=3)
    wrap_wide_tables(tokens, min_columns=3, min_header_chars=1000)
    assert len(_opening(tokens)) == 1


# ── Wrapper placement ────────────────────────────────────────────────


def test_wrapper_surrounds_the_table() -> None:
    tokens = _table(columns=DEFAULT_MIN_COLUMNS)
    wrap_wide_tables(tokens)
    assert _opening(tokens)[0] < _index(tokens, "table_open")
    assert _closing(tokens)[0] > _index(tokens, "table_close")


def test_table_as_first_token() -> None:
    tokens = _table(columns=DEFAULT_MIN_COLUMNS)
    wrap_wide_tables(tokens)
    assert _opening(tokens) == [0]
    assert tokens[1].type == "table_open"


def test_immediate_heading_is_pulled_into_the_wrapper() -> None:
    """Avoids an orphan heading at the bottom of a portrait page."""
    tokens = _heading("h2", "Title") + _table(DEFAULT_MIN_COLUMNS)
    wrap_wide_tables(tokens)
    assert _opening(tokens) == [0]
    assert tokens[1].type == "heading_open"


def test_heading_separated_by_a_paragraph_stays_outside() -> None:
    tokens = (
        _heading("h2", "Far")
        + _paragraph("separator")
        + _table(DEFAULT_MIN_COLUMNS)
    )
    wrap_wide_tables(tokens)
    assert _opening(tokens)[0] > _index(tokens, "heading_close")


def test_only_the_immediate_heading_is_pulled() -> None:
    tokens = (
        _heading("h2", "Distant")
        + _heading("h3", "Immediate")
        + _table(DEFAULT_MIN_COLUMNS)
    )
    wrap_wide_tables(tokens)
    div = _opening(tokens)[0]
    assert _index(tokens, "heading_open", "h2") < div
    assert _index(tokens, "heading_open", "h3") > div


# ── Multiple tables ──────────────────────────────────────────────────


def test_two_wide_tables_are_wrapped_independently() -> None:
    tokens = (
        _table(DEFAULT_MIN_COLUMNS)
        + _paragraph("between")
        + _table(DEFAULT_MIN_COLUMNS)
    )
    wrap_wide_tables(tokens)
    assert len(_opening(tokens)) == 2
    assert len(_closing(tokens)) == 2


def test_only_the_wide_table_is_wrapped() -> None:
    tokens = _table(3, 5) + _table(DEFAULT_MIN_COLUMNS)
    wrap_wide_tables(tokens)
    assert len(_opening(tokens)) == 1
    assert _opening(tokens)[0] > _index(tokens, "table_close")


# ── Manual containers and malformed streams ──────────────────────────


def test_table_inside_manual_container_is_not_wrapped_again() -> None:
    tokens = [
        _tok("container_landscape_open"),
        *_table(DEFAULT_MIN_COLUMNS),
        _tok("container_landscape_close"),
    ]
    wrap_wide_tables(tokens)
    assert _opening(tokens) == []


def test_legacy_container_alias_is_respected() -> None:
    tokens = [
        _tok("container_paisagem_open"),
        *_table(DEFAULT_MIN_COLUMNS),
        _tok("container_paisagem_close"),
    ]
    wrap_wide_tables(tokens)
    assert _opening(tokens) == []


def test_stray_container_close_does_not_block_wrapping() -> None:
    tokens = [_tok("container_landscape_close"), *_table(DEFAULT_MIN_COLUMNS)]
    wrap_wide_tables(tokens)
    assert len(_opening(tokens)) == 1


def test_missing_table_close_leaves_stream_untouched() -> None:
    tokens = _table(DEFAULT_MIN_COLUMNS)[:-1]  # drop table_close
    size = len(tokens)
    wrap_wide_tables(tokens)
    assert _opening(tokens) == []
    assert len(tokens) == size


# ── End to end through the real parser ───────────────────────────────

_WIDE = (
    "| a | b | c | d | e | f |\n"
    "|---|---|---|---|---|---|\n"
    "| 1 | 2 | 3 | 4 | 5 | 6 |\n"
)


def test_real_markdown_wide_table_is_wrapped() -> None:
    html = build_html(f"## Results\n\n{_WIDE}", "doc")
    assert '<div class="landscape">\n<h2>Results</h2>' in html


def test_auto_landscape_can_be_disabled() -> None:
    from markdown_to_pdf.renderer import RenderOptions

    html = build_html(_WIDE, "doc", RenderOptions(auto_landscape=False))
    assert "landscape" not in html


def test_tables_in_code_blocks_are_ignored() -> None:
    html = build_html(f"```\n{_WIDE}```\n", "doc")
    assert "landscape" not in html
