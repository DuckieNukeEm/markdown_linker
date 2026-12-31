"""Keep linkage and every page's backlinks section in step with the links.

``sync_links`` works in three passes:

1. record backlinks that already exist in page files (left by an earlier run
   or the old tool), dropping any that point at a missing page;
2. ``plan_sync`` compares each page's links with the stored linkage rows and
   returns what to add, update and delete (pure, no side effects);
3. ``apply_sync`` makes those changes in the pages and the database.

Nothing here writes files or commits; ``main`` does both once at the end.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, Optional

from markdown_linker.book import Book
from markdown_linker.markdown import Page
from markdown_linker.sql import PageDB
from markdown_linker.utils import (
    BROKEN,
    VALID,
    check_if_exists,
    format_rel_path,
)

# Old module name kept: it is part of the log output.
log = logging.getLogger("markdown_linker.weave.weave")

DEFAULT_BACKLINK_FILE_TYPES = (".md",)


@dataclass(frozen=True)
class LinkRow:
    """A regular link row to create/update in linkage."""

    source_id: str
    link: str
    status: str
    can_backlink: bool
    context: Optional[str] = None  # the line it is on (see link_contexts)


@dataclass(frozen=True)
class Backlink:
    """A backlink: ``target_path``'s page should list ``source``."""

    source_id: str
    target_path: str


@dataclass(frozen=True)
class StaleBacklink:
    """A stored backlink that should go: page at ``page_path`` lists
    ``link`` in its backlinks section; ``page_id`` owns the linkage row."""

    page_id: str
    page_path: str
    link: str


@dataclass(frozen=True)
class SyncPlan:
    upsert_links: tuple[LinkRow, ...] = ()
    delete_links: tuple[tuple[str, str], ...] = ()
    backlinks: tuple[Backlink, ...] = ()
    stale_backlinks: tuple[StaleBacklink, ...] = ()


def _file_part(link: str) -> str:
    return link.split("#", 1)[0].split("?", 1)[0]


def target_path(link: str, root_dir: str) -> Optional[str]:
    """Wiki-root path a link points at, or None for URLs / anchors."""
    status, _ = check_if_exists(link, root_dir)
    if status not in (VALID, BROKEN):
        return None
    return format_rel_path(_file_part(link), root_dir)


def _eligible(
    link: str, status: str, source: Page, root_dir: str, types: Sequence[str]
) -> Optional[str]:
    """Target path if this link should produce a backlink, else None."""
    if status != VALID:
        return None
    target = target_path(link, root_dir)
    if target is None or target == source.rel_path:
        return None
    return target if PurePosixPath(target).suffix.lower() in types else None


def _title(page: Page) -> str:
    return str(page.front_matter.get("title") or page.rel_path)


# ---------------------------------------------------------------------------
# pass 1: existing backlinks in files
# ---------------------------------------------------------------------------


def record_existing_backlinks(book: Book, page_db: PageDB) -> None:
    """Store every backlink found in a page file; drop dead or odd ones.

    Paths are normalised to wiki-root form (old files may lack the '/').
    Locked pages are left alone; pages with ``backlink: false`` lose all
    their backlinks.
    """
    for page in book.pages():
        if page.locked:
            continue
        if not page.accepts_backlinks:
            _clear_backlinks(page, page_db)
            continue
        for link, title in list(page.backlinks.items()):
            status, _ = check_if_exists(link, book.root_dir)
            normal = target_path(link, book.root_dir)
            if status != VALID or normal is None:
                log.info(
                    "%s: dropping backlink to missing %s", page.rel_path, link
                )
                page.link_del(link, backlink=True)
                continue
            if normal != link:
                page.link_del(link, backlink=True)
                page.link_add(normal, title, backlink=True)
            page_db.update_links(
                page.unique_id, normal, is_backlink=True, status=VALID
            )


def _clear_backlinks(page: Page, page_db: PageDB) -> None:
    for link in list(page.backlinks):
        page.link_del(link, backlink=True)
    page_db.delete_backlinks(page.unique_id)


# ---------------------------------------------------------------------------
# pass 2: plan
# ---------------------------------------------------------------------------


def _listed(
    book: Book, source: Page, target: str, stored: set[tuple[str, str]]
) -> bool:
    """True if ``source``'s backlink in ``target`` is stored and, when
    ``target`` is open, really in its section (else it was lost: re-add)."""
    page = book.pages_by_path.get(target)
    return (source.unique_id, target) in stored and (
        page is None or source.rel_path in page.backlinks
    )


def plan_sync(
    book: Book,
    wanted: dict[str, dict[str, str]],
    rows: Iterable[dict[str, Any]],
    backlink_file_types: Sequence[str] = DEFAULT_BACKLINK_FILE_TYPES,
) -> SyncPlan:
    """Diff the links on disk (``wanted``) against stored ``rows``."""
    rows = list(rows)  # shapes: see WEAVE_QUERY in sql/page_db.py
    # Link rows, keyed (linking page id, link as written).
    link_rows = {
        (r["unique_id"], r["source_to_target_link"]): r
        for r in rows
        if not r["is_backlink"]
    }
    # Backlink rows: unique_id is the linking page, file_path the page whose
    # backlinks section lists it, keyed (linking page id, listing page path).
    back_rows = [r for r in rows if r["is_backlink"]]
    stored_backs = {(r["unique_id"], r["file_path"]) for r in back_rows}

    upserts, backlinks, wanted_backs = [], [], set()
    for uid, links in wanted.items():
        source = book.by_id(uid)
        for link in links:
            status, _ = check_if_exists(link, book.root_dir)
            target = _eligible(
                link, status, source, book.root_dir, backlink_file_types
            )
            row = link_rows.get((uid, link))
            context = source.link_contexts.get(link)
            if (
                row is None
                or row["status"] != status
                or bool(row["can_backlink"]) != bool(target)
                or row.get("context") != context
            ):
                upserts.append(
                    LinkRow(uid, link, status, bool(target), context)
                )
            if target:
                wanted_backs.add((uid, target))
                if not _listed(book, source, target, stored_backs):
                    backlinks.append(Backlink(uid, target))

    deletes = tuple(
        key for key in link_rows if key[1] not in wanted.get(key[0], {})
    )
    stale = tuple(
        StaleBacklink(
            r["source_id"], r["file_path"], r["source_to_target_link"]
        )
        for r in back_rows
        if (r["unique_id"], r["file_path"]) not in wanted_backs
    )
    return SyncPlan(
        tuple(upserts), deletes, tuple(dict.fromkeys(backlinks)), stale
    )


# ---------------------------------------------------------------------------
# pass 3: apply
# ---------------------------------------------------------------------------


def apply_sync(plan: SyncPlan, book: Book, page_db: PageDB) -> None:
    for row in plan.upsert_links:
        page_db.update_links(
            row.source_id,
            row.link,
            is_backlink=False,
            can_backlink=row.can_backlink,
            status=row.status,
            context=row.context,
        )
    for source_id, link in plan.delete_links:
        page_db.update_links(source_id, link, is_backlink=False, delete=True)
    for backlink in plan.backlinks:
        _add_backlink(backlink, book, page_db)
    for stale in plan.stale_backlinks:
        page = book.get_page(stale.page_path)
        if page and page.locked:
            continue  # leave the locked file and its row as they are
        if page:
            page.link_del(stale.link, backlink=True)
        page_db.update_links(
            stale.page_id, stale.link, is_backlink=True, delete=True
        )


def _add_backlink(backlink: Backlink, book: Book, page_db: PageDB) -> None:
    source = book.by_id(backlink.source_id)
    target = book.get_page(backlink.target_path)
    if (
        source is None
        or target is None
        or target.locked
        or not target.accepts_backlinks
    ):
        return
    target.link_add(source.rel_path, _title(source), backlink=True)
    page_db.update_links(
        target.unique_id, source.rel_path, is_backlink=True, status=VALID
    )


def refresh_backlink_titles(book: Book) -> None:
    """Keep backlink titles current for pages that are already open."""
    titles = {page.rel_path: _title(page) for page in book.pages()}
    for page in book.pages():
        if page.locked:
            continue
        for link, title in list(page.backlinks.items()):
            if link in titles and titles[link] != title:
                page.link_add(link, titles[link], backlink=True)


def sync_links(
    book: Book,
    page_db: PageDB,
    backlink_file_types: Sequence[str] = DEFAULT_BACKLINK_FILE_TYPES,
) -> SyncPlan:
    """Sync linkage and backlinks sections for every page in ``book``."""
    types = tuple(t.lower() for t in backlink_file_types)
    record_existing_backlinks(book, page_db)
    wanted = book.links_on_disk()
    rows = page_db.pull_sync_rows(list(wanted))
    plan = plan_sync(book, wanted, rows, types)
    apply_sync(plan, book, page_db)
    refresh_backlink_titles(book)
    return plan
