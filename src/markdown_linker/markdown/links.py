"""Find every link in a page's text, with where its target is written.

Four forms, outside code:

* inline ``[text](target "tip")`` (also ``![image](...)``)
* wikilinks ``[[Name]]``, ``[[Name#anchor]]``, ``[[Name|text]]``
* reference links ``[text][label]``, ``[text][]`` and ``[text]``, through a
  definition ``[label]: target "tip"`` (labels ignore case and spacing)
* the definitions themselves, kept so ``move`` can rewrite their target

Each form is blanked out of the search text once found, so a later pattern
can't match inside it (``[x](/a.md)`` is not also a shortcut ``[x]``).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterator

from markdown_linker.markdown.code import _blank, mask_code

# [title](target) where target is <anything> or a run of non-space chars
# with balanced parentheses, optionally followed by a "tooltip".
LINK_REGEX = re.compile(
    r"\[((?:\\.|[^\\\]])+)\]\(\s*"
    r"(?:<([^>\n]+)>|((?:[^\s()]|\([^\s()]*\))+))"
    r"""(?:\s+(?:"[^"]*"|'[^']*'|\([^)]*\)))?\s*\)"""
)
WIKILINK_REGEX = re.compile(
    r"\[\[([^\[\]|#\n]+)(#[^\[\]|\n]*)?(?:\|([^\[\]\n]+))?\]\]"
)
DEFINITION_REGEX = re.compile(
    r"^ {0,3}\[([^\]\n]+)\]:[ \t]*(?:<([^>\n]+)>|(\S+))"
    r"""(?:[ \t]+(?:"[^"\n]*"|'[^'\n]*'|\([^)\n]*\)))?[ \t]*(?=\r?$)""",
    re.M,
)
FULL_REFERENCE_REGEX = re.compile(r"\[([^\]\n]+)\]\[([^\]\n]*)\]")
SHORTCUT_REFERENCE_REGEX = re.compile(r"(?<![\]\\])\[([^\]\n]+)\](?![\[(:])")

_ESCAPED = re.compile(r"\\([\\\[\]])")


def escape_title(title: str) -> str:
    """``A [x]`` -> ``A \\[x\\]``: safe as link text (``\\`` doubled too)."""
    return re.sub(r"([\\\[\]])", r"\\\1", title)


def unescape_title(text: str) -> str:
    """Undo escape_title: ``A \\[x\\]`` -> ``A [x]``."""
    return _ESCAPED.sub(r"\1", text)


INLINE, WIKI, DEFINITION, REFERENCE = (
    "inline",
    "wiki",
    "definition",
    "reference",
)


@dataclass(frozen=True)
class Link:
    """One link. ``raw`` is the target as written (``[[Name#a]]`` for a
    wikilink). ``start``/``end`` span the text ``move`` rewrites: the target
    (inside any <>) for inline links and definitions, the name for
    wikilinks; a reference use has no span of its own (-1). ``span`` is
    the whole link (a definition: its line, without the newline) and
    ``text_span`` the text shown (a wikilink's alias, else its name)."""

    kind: str
    title: str
    raw: str
    start: int
    end: int
    angled: bool = False
    span: tuple[int, int] = (-1, -1)
    text_span: tuple[int, int] = (-1, -1)


def _label(text: str) -> str:
    return " ".join(text.split()).lower()


def _target(
    match: re.Match, angled: int, bare: int
) -> tuple[str, int, int, bool]:
    group = angled if match.group(angled) else bare
    return (
        match.group(group),
        match.start(group),
        match.end(group),
        group == angled,
    )


def find_links(text: str) -> list[Link]:
    """Every link in ``text`` (code excluded), in the order written."""
    found, masked = [], mask_code(text)
    definitions: dict[str, str] = {}

    def take(regex: re.Pattern) -> Iterator[re.Match]:
        nonlocal masked
        matches = list(regex.finditer(masked))
        masked = _blank(masked, [m.span() for m in matches])
        return iter(matches)

    for m in take(WIKILINK_REGEX):
        name = m.group(1).strip()
        raw = f"[[{name}{m.group(2) or ''}]]"
        title = (m.group(3) or name).strip()
        shown = m.span(3) if m.group(3) else m.span(1)
        found.append(
            Link(WIKI, title, raw, m.start(1), m.end(1), False, m.span(), shown)
        )
    for kind, regex in ((INLINE, LINK_REGEX), (DEFINITION, DEFINITION_REGEX)):
        for m in take(regex):
            raw, start, end, angled = _target(m, 2, 3)
            if kind == DEFINITION:
                definitions.setdefault(_label(m.group(1)), raw)
            found.append(
                Link(
                    kind,
                    m.group(1),
                    raw,
                    start,
                    end,
                    angled,
                    m.span(),
                    m.span(1),
                )
            )
    for regex in (FULL_REFERENCE_REGEX, SHORTCUT_REFERENCE_REGEX):
        for m in take(regex):
            full = regex is FULL_REFERENCE_REGEX and m.group(2)  # not [x][]
            label = _label(m.group(2) if full else m.group(1))
            if label in definitions:
                found.append(
                    Link(
                        REFERENCE,
                        m.group(1),
                        definitions[label],
                        m.start(),
                        -1,
                        span=m.span(),
                        text_span=m.span(1),
                    )
                )
    return sorted(found, key=lambda link: link.start)


def link_finder(text: str) -> dict[str, str]:
    """{target as written: title} for every link in ``text`` (code
    excluded; a trailing tooltip dropped; definitions aren't links)."""
    return {
        link.raw: unescape_title(link.title)
        for link in find_links(text)
        if link.kind != DEFINITION
    }


CONTEXT_LENGTH = 120  # characters, "…" included
_LINE_MARKER = re.compile(r"^\s*(?:[-*+>]\s+|\d+[.)]\s+)*")


def plain_text(text: str) -> str:
    """``text`` with every link replaced by the text it shows (definitions
    dropped) and whitespace collapsed."""
    pieces, last = [], 0
    for link in find_links(text):
        start, end = link.span
        shown = "" if link.kind == DEFINITION else text[slice(*link.text_span)]
        pieces += [text[last:start], shown]
        last = end
    return " ".join(("".join(pieces) + text[last:]).split())


def link_contexts(text: str) -> dict[str, str]:
    """{target as written: the line it is on, as plain text} for the first
    link to each target; lines longer than CONTEXT_LENGTH are cut with "…"."""
    contexts: dict[str, str] = {}
    for link in find_links(text):
        if link.kind == DEFINITION or link.raw in contexts:
            continue
        begin = text.rfind("\n", 0, link.span[0]) + 1
        end = text.find("\n", link.span[0])
        line = text[begin : len(text) if end < 0 else end]
        plain = plain_text(_LINE_MARKER.sub("", line, count=1))
        if len(plain) > CONTEXT_LENGTH:
            plain = plain[: CONTEXT_LENGTH - 1].rstrip() + "…"
        contexts[link.raw] = plain
    return contexts
