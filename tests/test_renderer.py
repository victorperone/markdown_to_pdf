"""Tests for HTML generation in :mod:`markdown_to_pdf.renderer`."""

from __future__ import annotations

import pytest

from markdown_to_pdf import __version__
from markdown_to_pdf.renderer import (
    RenderOptions,
    build_html,
    get_parser,
    highlight_code,
    parse_front_matter,
    pygments_css,
)


def _body(html: str) -> str:
    return html.split("<body>", 1)[1].split("</body>", 1)[0]


# ── Document skeleton ────────────────────────────────────────────────


def test_document_skeleton() -> None:
    html = build_html("# Title", "doc")
    assert html.startswith("<!DOCTYPE html>")
    assert '<html lang="en">' in html
    assert '<meta charset="utf-8">' in html
    assert "<title>doc</title>" in html
    assert f'content="markdown-to-pdf {__version__}"' in html


def test_title_is_html_escaped() -> None:
    """``<``, ``>`` and ``&`` in file names must not inject markup."""
    html = build_html("text", "report <b> & co")
    title = html.split("<title>")[1].split("</title>")[0]
    assert title == "report &lt;b&gt; &amp; co"


def test_markdown_is_rendered_in_body() -> None:
    body = _body(build_html("# My Title\n\nParagraph.", "doc"))
    assert "<h1>My Title</h1>" in body
    assert "<p>Paragraph.</p>" in body


def test_empty_markdown_is_valid() -> None:
    assert build_html("", "empty").startswith("<!DOCTYPE html>")


def test_default_language_option() -> None:
    html = build_html("x", "doc", RenderOptions(lang="pt-BR"))
    assert '<html lang="pt-BR">' in html


# ── Front matter ─────────────────────────────────────────────────────

_FRONT_MATTER = """---
title: "Quarterly Report"
author: Jane Doe
lang: pt-BR
tags: [a, b]
---

# Body
"""


def test_front_matter_feeds_metadata() -> None:
    html = build_html(_FRONT_MATTER, "fallback")
    assert "<title>Quarterly Report</title>" in html
    assert '<meta name="author" content="Jane Doe">' in html
    assert '<html lang="pt-BR">' in html


def test_front_matter_is_not_rendered() -> None:
    body = _body(build_html(_FRONT_MATTER, "fallback"))
    assert "Jane Doe" not in body
    assert "<h1>Body</h1>" in body


def test_parse_front_matter_without_block() -> None:
    tokens = get_parser(RenderOptions()).parse("# No front matter")
    assert parse_front_matter(tokens) == {}


def test_author_meta_is_omitted_when_missing() -> None:
    assert 'name="author"' not in build_html("# x", "doc")


# ── Markdown features ────────────────────────────────────────────────


def test_hard_breaks_are_on_by_default() -> None:
    assert "line one<br" in build_html("line one\nline two", "doc")


def test_hard_breaks_can_be_disabled() -> None:
    html = build_html("one\ntwo", "doc", RenderOptions(hard_breaks=False))
    assert "<br" not in html


@pytest.mark.parametrize(
    ("markdown", "expected"),
    [
        ("~~gone~~", "<s>gone</s>"),
        ("| a |\n|---|\n| 1 |", "<table>"),
        ("Text[^1]\n\n[^1]: Note", 'class="footnotes"'),
        ("Term\n: Definition", "<dl>"),
        ("<span>raw</span>", "<span>raw</span>"),
    ],
)
def test_supported_syntax(markdown: str, expected: str) -> None:
    assert expected in build_html(markdown, "doc")


def test_task_lists_use_ballot_boxes() -> None:
    body = _body(build_html("- [x] done\n- [ ] todo", "doc"))
    assert "<input" not in body
    assert '<span class="task-box">☑</span> done' in body
    assert '<span class="task-box">☐</span> todo' in body


@pytest.mark.parametrize("name", ["landscape", "paisagem"])
def test_manual_landscape_containers(name: str) -> None:
    body = _body(build_html(f":::{name}\nwide content\n:::", "doc"))
    assert '<div class="landscape">' in body


# ── Syntax highlighting ──────────────────────────────────────────────


def test_fenced_code_is_highlighted() -> None:
    html = build_html("```python\nimport os\n```", "doc")
    assert '<span class="kn">import</span>' in html


def test_highlighting_can_be_disabled() -> None:
    options = RenderOptions(highlight_code=False)
    html = build_html("```python\nimport os\n```", "doc", options)
    assert "<span" not in html


@pytest.mark.parametrize("lang", ["", "not-a-real-language"])
def test_unknown_language_falls_back_to_plain_text(lang: str) -> None:
    assert highlight_code("x < y", lang, "") == ""
    html = build_html(f"```{lang}\nx < y\n```", "doc")
    assert "x &lt; y" in html


def test_pygments_css_is_a_stylesheet() -> None:
    """Regression: the rules used to be a stringified Python list."""
    css = pygments_css()
    assert not css.startswith("[")
    assert "pre code .k {" in css


def test_parser_is_cached_per_option_set() -> None:
    assert get_parser(RenderOptions()) is get_parser(RenderOptions())
    assert get_parser(RenderOptions()) is not get_parser(
        RenderOptions(hard_breaks=False)
    )
