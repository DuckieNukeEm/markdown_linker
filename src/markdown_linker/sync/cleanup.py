"""Remove deleted (or moved-away) pages from linkage, md_tracker and the
backlinks sections that mention them."""

from __future__ import annotations

import logging
from collections.abc import Sequence

from markdown_linker.book import Book
from markdown_linker.sql import PageDB
from markdown_linker.utils import VALID, check_if_exists, format_rel_path

# Old module name kept: it is part of the log output.
log = logging.getLogger("markdown_linker.weave.cleanup")


def remove_links_of_deleted_pages(
    book: Book, page_db: PageDB, paths: Sequence[str]
) -> None:
    """Delete every link and backlink owned by, or pointing at, ``paths``.

    Must run while the md_tracker rows for ``paths`` still exist.
    """
    rel_paths = [format_rel_path(p, book.root_dir) for p in paths]
    for row in page_db.pull_deleted_page_rows(rel_paths):
        link = row["source_to_target_link"]
        is_backlink = bool(row["is_backlink"])
        if is_backlink:
            _drop_from_live_page(book, row["file_path"], link)
        page_db.update_links(
            row["source_id"], link, is_backlink=is_backlink, delete=True
        )


def _drop_from_live_page(book: Book, page_path: str, link: str) -> None:
    status, _ = check_if_exists(page_path, book.root_dir)
    if status != VALID:
        return  # the page holding this backlink is itself gone
    page = book.get_page(page_path)
    if page and not page.locked:
        page.link_del(link, backlink=True)


def remove_md(page_db: PageDB, paths: Sequence[str], root_dir: str) -> None:
    for path in paths:
        page_db.delete_md(format_rel_path(path, root_dir))


def validate_book(book: Book, page_db: PageDB) -> list[str]:
    """Clean up md_tracker rows whose page is no longer at that path.

    Pages skipped for bad front matter are left alone. Returns the paths
    that were cleaned up.
    """
    missing = [
        row["file_path"]
        for row in page_db.pull_md()
        if row["file_path"] not in book.skipped
        and getattr(book.pages_by_path.get(row["file_path"]), "unique_id", None)
        != row["unique_id"]
    ]
    if missing:
        log.info("cleaning up %d missing page(s): %s", len(missing), missing)
        remove_links_of_deleted_pages(book, page_db, missing)
        remove_md(page_db, missing, book.root_dir)
    return missing
