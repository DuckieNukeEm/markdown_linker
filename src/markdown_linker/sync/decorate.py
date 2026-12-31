"""BACKLINK_CONTEXT and BACKLINK_GROUP_BY_TYPE: what each backlinks line
says besides the link.

A section's look depends on the pages that link to it (their type, the line
their link is on), so with either setting on, ``open_link_targets`` opens
every page an open page links to, before sync_links; ``decorate_backlinks`` then
re-renders each open page's section from the database.
"""

from __future__ import annotations

from collections.abc import Sequence

from markdown_linker.book import Book
from markdown_linker.sql import PageDB
from markdown_linker.sync.sync_links import _eligible
from markdown_linker.utils import VALID, check_if_exists


def open_link_targets(book: Book, types: Sequence[str]) -> None:
    """Open every page that an open page links to (and could backlink)."""
    for page in book.pages():
        for link in list(page.links):
            status, _ = check_if_exists(link, book.root_dir)
            if status == VALID:
                target = _eligible(link, status, page, book.root_dir, types)
                if target:
                    book.get_page(target)


def decorate_backlinks(
    book: Book, page_db: PageDB, context: bool, group_by_type: bool
) -> None:
    """Set each open page's backlink contexts / types and mark it for saving
    if its section changes. With both off, only sections written with them
    on are re-rendered (back to plain)."""
    for page in book.pages():
        if page.locked or not (context or group_by_type or page.decorated):
            continue
        linked = page_db.linked_from(page.unique_id)
        page.backlink_contexts = (
            {p: c for p, (_, c) in linked.items() if c} if context else {}
        )
        page.backlink_types = (
            {p: t for p, (t, _) in linked.items()} if group_by_type else None
        )
        if page.render_backlinks() != page.content["backlinks"]:
            page.need_update = True
