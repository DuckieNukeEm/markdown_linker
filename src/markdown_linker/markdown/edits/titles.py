"""PROPAGATE_TITLES: when a page's title changes, link text that was exactly
the old title becomes the new one, in every page that links to it.

Only the text shown changes: ``[Old](/p.md)``, ``[[Old]]`` (whose name is
the title; matched ignoring case, as wikilinks are) and ``[[x|Old]]``. Other
text (``[the old one](/p.md)``) is left alone. Locked pages are not written.
"""

from __future__ import annotations

import dataclasses
import logging
from pathlib import Path
from typing import Optional

from markdown_linker.book import Book
from markdown_linker.markdown.edits.move import Edit, edit_links
from markdown_linker.markdown.links import (
    DEFINITION,
    WIKI,
    Link,
    escape_title,
    unescape_title,
)
from markdown_linker.sql import PageDB

# Old module name kept: it is part of the log output.
log = logging.getLogger("markdown_linker.titles")


def retitle_edit(text: str, old: str, new: str) -> Edit:
    """An Edit that swaps link text equal to ``old`` for ``new``."""

    def retitle(link: Link) -> Optional[tuple[int, int, str]]:
        start, end = link.text_span
        shown = text[start:end]
        is_name = link.kind == WIKI and (start, end) == (link.start, link.end)
        if is_name:
            same, text_new = shown.strip().lower() == old.lower(), new
        else:  # link text: [ ] \ are escaped there
            same, text_new = unescape_title(shown) == old, escape_title(new)
        return (
            (start, end, text_new) if same and link.kind != DEFINITION else None
        )

    return retitle


def propagate_titles(
    book: Book, page_db: PageDB, renamed: dict[str, str]
) -> None:
    """Retitle links to each renamed page ({wiki path: old title}) in the
    pages that link to it (opened as needed)."""
    assert book.index is not None  # set by Book.populate
    # [[Old title]] must still find the page to be rewritten.
    old_index = dataclasses.replace(
        book.index,
        titles={
            **book.index.titles,
            **{old.lower(): (path,) for path, old in renamed.items()},
        },
    )
    root = Path(book.root_dir)
    for path, old in renamed.items():
        new = str(book.pages_by_path[path].front_matter["title"])
        rows = page_db.linked_from(book.pages_by_path[path].unique_id)
        for source in sorted(rows):
            page = book.get_page(source)
            if page is None:
                continue
            core = page.content["core"]
            text, changed = edit_links(
                core,
                path,
                root,
                page.rel_path,
                old_index,
                retitle_edit(core, old, new),
            )
            if not changed:
                continue
            if page.locked:
                log.warning(
                    "%s is locked: links titled %r were not changed",
                    page.rel_path,
                    old,
                )
                continue
            page.content["core"] = text
            page.populate_links()
            page.resolve_links(book.index)
            page.need_update = True
            log.info(
                "%s: %d link(s) retitled %r", page.rel_path, len(changed), new
            )
