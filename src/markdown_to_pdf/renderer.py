"""Markdown to HTML rendering.

The parser is `markdown-it-py`_ configured as CommonMark plus GitHub
style tables and strikethrough, extended with these plugins:

* front matter (``title``, ``author`` and ``lang`` feed the PDF
  metadata),
* footnotes, task lists and definition lists,
* a ``:::landscape`` container to force landscape pages manually,
* syntax highlighting of fenced code blocks through Pygments.

On top of that a custom *core rule* (:func:`wrap_wide_tables`) detects
wide tables and wraps them in ``<div class="landscape">`` so that they
are printed on an A4 landscape page.

This module does **not** depend on WeasyPrint, so it can be imported
and tested on machines without the Pango system libraries.

.. _markdown-it-py: https://markdown-it-py.readthedocs.io
"""

from __future__ import annotations

import functools
import re
from collections.abc import Callable, MutableSequence, Sequence
from dataclasses import dataclass
from html import escape
from typing import Any

from markdown_it import MarkdownIt
from markdown_it.rules_core import StateCore
from markdown_it.token import Token
from mdit_py_plugins.container import container_plugin
from mdit_py_plugins.deflist import deflist_plugin
from mdit_py_plugins.footnote import footnote_plugin
from mdit_py_plugins.front_matter import front_matter_plugin
from mdit_py_plugins.tasklists import tasklists_plugin
from pygments import highlight as pygments_highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

from markdown_to_pdf import __version__

#: CSS class that switches an element to the named landscape page.
LANDSCAPE_CLASS = "landscape"

#: Container names accepted for manual landscape sections. ``paisagem``
#: is kept as a backwards-compatible alias for documents written for
#: the original Portuguese version of this tool.
LANDSCAPE_CONTAINERS = ("landscape", "paisagem")

#: Default thresholds that make a table "wide".
DEFAULT_MIN_COLUMNS = 6
DEFAULT_MIN_HEADER_CHARS = 85

#: Pygments theme used for fenced code blocks.
PYGMENTS_STYLE = "friendly"

_WRAPPER_OPEN = f'<div class="{LANDSCAPE_CLASS}">\n'
_WRAPPER_CLOSE = "</div>\n"

# Task list checkbox emitted by the tasklists plugin.
_CHECKBOX_RE = re.compile(r'^<input class="task-list-item-checkbox"')
_CHECKED = "\u2611"  # ☑
_UNCHECKED = "\u2610"  # ☐

# "key: value" lines of a YAML front matter block. Only flat string
# values are needed, so a full YAML parser is not required.
_FRONT_MATTER_LINE_RE = re.compile(r"^(\w+)\s*:\s*(.*?)\s*$")


@dataclass(frozen=True)
class RenderOptions:
    """Settings that affect how Markdown is turned into HTML.

    Instances are immutable and hashable, so they can be shared with
    worker processes and used as cache keys.

    Attributes:
        hard_breaks: Turn single newlines into ``<br>`` (keeps the line
            layout of OCR output and plain-text notes).
        auto_landscape: Detect wide tables automatically.
        min_columns: Tables with at least this many columns are wide.
        min_header_chars: Tables whose header row has at least this
            many characters are wide.
        highlight_code: Colour fenced code blocks with Pygments.
        lang: Default document language (``<html lang>``).
    """

    hard_breaks: bool = True
    auto_landscape: bool = True
    min_columns: int = DEFAULT_MIN_COLUMNS
    min_header_chars: int = DEFAULT_MIN_HEADER_CHARS
    highlight_code: bool = True
    lang: str = "en"


@dataclass(frozen=True, slots=True)
class DocumentMeta:
    """Metadata written to the HTML ``<head>`` (and so to the PDF).

    Attributes:
        title: Document title.
        author: Optional author.
        lang: BCP 47 language tag.
    """

    title: str
    author: str | None
    lang: str


# ── Wide table detection ─────────────────────────────────────────────


def _is_wide_table(
    tokens: Sequence[Token],
    table_open: int,
    min_columns: int,
    min_header_chars: int,
) -> tuple[bool, int]:
    """Measure the header row of the table at ``table_open``.

    Args:
        tokens: Token stream.
        table_open: Index of a ``table_open`` token.
        min_columns: Column threshold.
        min_header_chars: Header length threshold.

    Returns:
        ``(is_wide, header_end)`` where ``header_end`` is the index of
        the first ``tr_close`` (or ``table_close``) after the header.
    """
    columns = 0
    header_chars = 0
    index = table_open + 1
    while index < len(tokens) and tokens[index].type not in (
        "tr_close",
        "table_close",
    ):
        if tokens[index].type == "th_open":
            columns += 1
        elif tokens[index].type == "inline":
            header_chars += len(tokens[index].content)
        index += 1
    wide = columns >= min_columns or header_chars >= min_header_chars
    return wide, index


def _heading_start(tokens: Sequence[Token], table_open: int) -> int:
    """Return where the landscape wrapper should start.

    A heading placed immediately before the table is pulled into the
    wrapper. Otherwise it would be left "orphaned" at the bottom of
    the previous portrait page.

    Args:
        tokens: Token stream.
        table_open: Index of a ``table_open`` token.

    Returns:
        Index of the heading's ``heading_open`` token, or
        ``table_open`` when the table is not directly preceded by a
        heading.
    """
    # A heading is always the triple heading_open / inline /
    # heading_close.
    if (
        table_open >= 3
        and tokens[table_open - 1].type == "heading_close"
        and tokens[table_open - 3].type == "heading_open"
    ):
        return table_open - 3
    return table_open


def wrap_wide_tables(
    tokens: MutableSequence[Token],
    min_columns: int = DEFAULT_MIN_COLUMNS,
    min_header_chars: int = DEFAULT_MIN_HEADER_CHARS,
) -> None:
    """Wrap wide tables in a landscape ``<div>``, in place.

    Tables already inside a manual ``:::landscape`` container are left
    untouched. Malformed streams (a ``table_open`` without matching
    ``table_close``) are ignored rather than raising.

    Args:
        tokens: Token stream produced by markdown-it (mutated).
        min_columns: Tables with at least this many columns are wide.
        min_header_chars: Tables whose header row has at least this
            many characters are wide.
    """
    open_types = {f"container_{name}_open" for name in LANDSCAPE_CONTAINERS}
    close_types = {f"container_{name}_close" for name in LANDSCAPE_CONTAINERS}

    depth = 0  # nesting level of manual landscape containers
    index = 0
    while index < len(tokens):
        token = tokens[index]

        if token.type in open_types:
            depth += 1
        elif token.type in close_types:
            # max() guards against a stray closing token.
            depth = max(0, depth - 1)
        elif token.type == "table_open" and depth == 0:
            wide, header_end = _is_wide_table(
                tokens, index, min_columns, min_header_chars
            )
            if wide:
                table_close = header_end
                while (
                    table_close < len(tokens)
                    and tokens[table_close].type != "table_close"
                ):
                    table_close += 1

                if table_close < len(tokens):
                    start = _heading_start(tokens, index)
                    # Insert the closing tag first so that ``start``
                    # (which is <= table_close) stays valid.
                    tokens.insert(table_close + 1, _html_block(_WRAPPER_CLOSE))
                    tokens.insert(start, _html_block(_WRAPPER_OPEN))
                    # Resume right after the inserted closing tag.
                    index = table_close + 3
                    continue
        index += 1


def _html_block(content: str) -> Token:
    """Create a raw HTML block token."""
    token = Token("html_block", "", 0)
    token.content = content
    token.block = True
    return token


# ── Plugins ──────────────────────────────────────────────────────────


def _render_landscape_container(
    renderer: Any,
    tokens: Sequence[Token],
    idx: int,
    options: Any,
    env: Any,
) -> str:
    """Render every landscape container alias as the same CSS class."""
    if tokens[idx].nesting == 1:
        tokens[idx].attrJoin("class", LANDSCAPE_CLASS)
    return str(renderer.renderToken(tokens, idx, options, env))


def highlight_code(code: str, lang: str, _attrs: str) -> str:
    """Highlight a fenced code block with Pygments.

    Args:
        code: Source code.
        lang: Language given after the opening fence (may be empty).
        _attrs: Extra fence attributes (unused).

    Returns:
        Highlighted HTML (``<span>`` elements only), or an empty string
        so that markdown-it falls back to plain escaped text.
    """
    if not lang:
        return ""
    try:
        lexer = get_lexer_by_name(lang)
    except ClassNotFound:
        return ""
    formatter = HtmlFormatter(nowrap=True)
    return str(pygments_highlight(code, lexer, formatter))


@functools.cache
def pygments_css() -> str:
    """Return the CSS rules for highlighted code tokens."""
    formatter = HtmlFormatter(style=PYGMENTS_STYLE)
    # get_token_style_defs() returns one rule per list item.
    rules = formatter.get_token_style_defs("pre code")  # type: ignore[no-untyped-call]
    return "\n".join(rules)


def replace_task_checkboxes(tokens: Sequence[Token]) -> None:
    """Swap task list ``<input>`` boxes for ballot box characters.

    WeasyPrint lays form controls out as blocks, which pushes the task
    text to the next line. ``☐``/``☑`` glyphs flow with the text and
    remain searchable in the PDF.

    Args:
        tokens: Token stream produced by markdown-it (mutated).
    """
    for token in tokens:
        if token.type != "inline" or not token.children:
            continue
        for child in token.children:
            if child.type == "html_inline" and _CHECKBOX_RE.match(
                child.content
            ):
                glyph = _CHECKED if "checked" in child.content else _UNCHECKED
                child.content = f'<span class="task-box">{glyph}</span>'


@functools.lru_cache(maxsize=8)
def get_parser(options: RenderOptions) -> MarkdownIt:
    """Build (once per process and option set) the Markdown parser.

    Args:
        options: Rendering settings.

    Returns:
        A configured :class:`~markdown_it.MarkdownIt` instance.
    """
    config: dict[str, Any] = {"breaks": options.hard_breaks}
    if options.highlight_code:
        config["highlight"] = highlight_code

    parser = (
        MarkdownIt("commonmark", config)
        .enable("table")
        .enable("strikethrough")
        .use(front_matter_plugin)
        .use(footnote_plugin)
        .use(tasklists_plugin)
        .use(deflist_plugin)
    )
    for name in LANDSCAPE_CONTAINERS:
        parser.use(container_plugin, name, render=_render_landscape_container)

    parser.core.ruler.push(
        "task_list_glyphs", lambda state: replace_task_checkboxes(state.tokens)
    )
    if options.auto_landscape:
        rule = _make_landscape_rule(
            options.min_columns, options.min_header_chars
        )
        parser.core.ruler.push("auto_landscape_tables", rule)
    return parser


def _make_landscape_rule(
    min_columns: int, min_header_chars: int
) -> Callable[[StateCore], None]:
    """Bind the thresholds into a markdown-it core rule."""

    def rule(state: StateCore) -> None:
        wrap_wide_tables(state.tokens, min_columns, min_header_chars)

    return rule


# ── Front matter ─────────────────────────────────────────────────────


def parse_front_matter(tokens: Sequence[Token]) -> dict[str, str]:
    """Extract flat ``key: value`` pairs from a YAML front matter block.

    Args:
        tokens: Token stream (only the first token is inspected).

    Returns:
        Lower-cased keys mapped to unquoted values. Empty when the
        document has no front matter.
    """
    if not tokens or tokens[0].type != "front_matter":
        return {}
    values: dict[str, str] = {}
    for line in tokens[0].content.splitlines():
        match = _FRONT_MATTER_LINE_RE.match(line)
        if match and match.group(2):
            values[match.group(1).lower()] = match.group(2).strip("\"'")
    return values


# ── Public API ───────────────────────────────────────────────────────


def render_body(
    markdown_text: str, options: RenderOptions
) -> tuple[str, dict[str, str]]:
    """Render Markdown to an HTML fragment.

    Args:
        markdown_text: Markdown source.
        options: Rendering settings.

    Returns:
        ``(html_fragment, front_matter)``.
    """
    parser = get_parser(options)
    env: dict[str, Any] = {}
    tokens = parser.parse(markdown_text, env)
    front_matter = parse_front_matter(tokens)
    return parser.renderer.render(tokens, parser.options, env), front_matter


def build_html(
    markdown_text: str,
    fallback_title: str,
    options: RenderOptions | None = None,
) -> str:
    """Render a complete, standalone HTML document.

    Args:
        markdown_text: Markdown source.
        fallback_title: Title used when the front matter has none
            (usually the file name without extension).
        options: Rendering settings (defaults when omitted).

    Returns:
        HTML5 document ready to be handed to WeasyPrint.
    """
    options = options or RenderOptions()
    body, front_matter = render_body(markdown_text, options)
    meta = DocumentMeta(
        title=front_matter.get("title", fallback_title),
        author=front_matter.get("author"),
        lang=front_matter.get("lang", options.lang),
    )

    head = [
        '<meta charset="utf-8">',
        f"<title>{escape(meta.title)}</title>",
        '<meta name="generator" '
        f'content="markdown-to-pdf {escape(__version__)}">',
    ]
    if meta.author:
        head.append(f'<meta name="author" content="{escape(meta.author)}">')

    return (
        "<!DOCTYPE html>\n"
        f'<html lang="{escape(meta.lang)}">\n'
        f"<head>{''.join(head)}</head>\n"
        f"<body>\n{body}</body>\n"
        "</html>\n"
    )
