"""``markdown_linker mentions``: other pages' titles written in a page's
text but not linked.

Searched: body text only, not front matter, code, links, headings or the
backlinks section. A title matches as whole words, ignoring case; the longer
of two overlapping titles wins. Titles shared by two pages, and pages the
page already links to, are skipped. Each page lists the first mention of
each title only; ``fix_mentions`` links that one.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from markdown_linker.markdown.code import _blank, mask_code
from markdown_linker.markdown.edits.move import (
    Rewrite,
    _locked,
    _title,
    read_page,
    read_wiki,
)
from markdown_linker.markdown.links import find_links
from markdown_linker.markdown.page import backlinks_span, format_link
from markdown_linker.utils import format_abs_path
from markdown_linker.utils.paths import LinkIndex, resolve_link, split_target
from markdown_linker.yaml import yaml_splitter

# Old module name kept: it is part of the log output.
log = logging.getLogger("markdown_linker.mentions")

DEFAULT_MIN_LENGTH = 4
_HEADING = re.compile(r"^ {0,3}#{1,6}(?:[ \t].*)?$", re.M)


@dataclass(frozen=True)
class Mention:
    page: str  # wiki path of the page the title is written in
    title: str  # the mentioned page's title
    target: str  # the mentioned page's wiki path
    line: int  # 1-based, in the file
    start: int  # offsets of the words in the file
    end: int


def searchable(text: str) -> str:
    """``text`` with everything but body prose blanked (same offsets)."""
    body = len(yaml_splitter(text)[1])
    masked = _blank(mask_code(text), [(0, len(text) - body)])
    section = backlinks_span(text)
    if section:
        masked = _blank(masked, [section])
    masked = _blank(masked, [link.span for link in find_links(text)])
    return _blank(masked, [m.span() for m in _HEADING.finditer(masked)])


def _titles(texts: dict[str, str], min_length: int) -> dict[str, tuple]:
    """{lowercase title: (path, title)} for titles only one page has."""
    seen: dict[str, list] = {}
    for path, text in texts.items():
        title = str(_title(text) or "").strip()
        if len(title) >= min_length:
            seen.setdefault(title.lower(), []).append((path, title))
    return {key: pages[0] for key, pages in seen.items() if len(pages) == 1}


def _linked(text: str, path: str, root: Path, index: LinkIndex) -> set[str]:
    return {
        split_target(resolve_link(link.raw, path, root, index))[0]
        for link in find_links(text)
    }


def find_mentions(
    root: Path,
    min_length: int = DEFAULT_MIN_LENGTH,
    skip: Iterable[str] = (),
) -> list[Mention]:
    """First unlinked mention of each other page's title, per page."""
    root = Path(root)
    texts, index = read_wiki(root, skip)
    titles = _titles(texts, min_length)
    if not titles:
        return []
    names = sorted(titles, key=len, reverse=True)  # longest first
    pattern = re.compile(
        r"(?<!\w)(?:" + "|".join(map(re.escape, names)) + r")(?!\w)", re.I
    )
    found = []
    for path, text in texts.items():
        done = _linked(text, path, root, index) | {path}
        for match in pattern.finditer(searchable(text)):
            target, title = titles.get(match.group().lower(), (path, ""))
            if target in done:
                continue
            done.add(target)
            line = text.count("\n", 0, match.start()) + 1
            found.append(
                Mention(path, title, target, line, match.start(), match.end())
            )
    return found


def fix_mentions(root: Path, mentions: Iterable[Mention]) -> list[Rewrite]:
    """Pages with each mention made a link (its words kept); locked pages
    are skipped with a warning."""
    by_page: dict[str, list[Mention]] = {}
    for mention in mentions:
        by_page.setdefault(mention.page, []).append(mention)
    rewrites = []
    for path, found in by_page.items():
        file = Path(format_abs_path(path, root))
        text = read_page(file)
        if _locked(text):
            log.warning(
                "%s is locked: %d mention(s) not linked", path, len(found)
            )
            continue
        for m in sorted(found, key=lambda m: m.start, reverse=True):
            link = format_link(text[m.start : m.end], m.target)
            text = text[: m.start] + link + text[m.end :]
        rewrites.append(Rewrite(path, text, len(found)))
    return rewrites
