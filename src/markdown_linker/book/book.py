"""The set of open pages for one run."""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from markdown_linker.markdown import Page
from markdown_linker.markdown.page import PageReadError
from markdown_linker.sql import PageDB
from markdown_linker.utils import format_abs_path, format_rel_path
from markdown_linker.utils.paths import LinkIndex, build_index, is_skipped
from markdown_linker.yaml import (
    DEFAULT_PAGE_TYPES,
    FrontMatterError,
    is_generated,
)

log = logging.getLogger(__name__)


class DuplicateIdError(RuntimeError):
    """Two or more pages share a front matter id; the run must stop."""


def check_unique_ids(ids: Iterable[tuple[str, str]]) -> None:
    """Raise DuplicateIdError listing every id used by 2+ pages, given
    (id, wiki path) pairs."""
    paths_by_id: dict[str, list[str]] = defaultdict(list)
    for uid, path in ids:
        paths_by_id[uid].append(path)
    duplicates = {i: p for i, p in paths_by_id.items() if len(p) > 1}
    if duplicates:
        detail = "; ".join(
            f"{uid}: {', '.join(sorted(paths))}"
            for uid, paths in sorted(duplicates.items())
        )
        raise DuplicateIdError(f"duplicate page ids: {detail}")


def _text(value: Any) -> Optional[str]:
    return None if value is None else str(value)


@dataclass
class Book:
    """Pages keyed by wiki-root path (``pages_by_path``)."""

    files: Sequence[str]
    root_dir: str
    pages_by_path: dict[str, Page] = field(default_factory=dict)
    skipped: list[str] = field(default_factory=list)
    tag_case: str = "keep"
    page_types: Sequence[str] = DEFAULT_PAGE_TYPES
    # Wiki paths (pages or folders) never opened as pages: generated ones.
    excluded: Sequence[str] = ()
    titles: Mapping[str, Optional[str]] = field(default_factory=dict)
    index: Optional[LinkIndex] = None  # for [[wikilinks]]; set by populate

    def populate(self) -> None:
        """Open every file in ``files`` (pages with bad YAML are skipped),
        then resolve their links. ``titles`` ({wiki path: title}, e.g. from
        the database) plus the open pages' titles let [[Title]] resolve."""
        for file in self.files:
            self._open(format_rel_path(file, self.root_dir))
        open_titles = {
            p.rel_path: p.front_matter.get("title") for p in self.pages()
        }
        self.index = build_index(
            self.root_dir, {**self.titles, **open_titles}, self.excluded
        )
        for page in self.pages():
            page.resolve_links(self.index)

    def _open(self, rel_path: str) -> Optional[Page]:
        if is_skipped(rel_path, self.excluded):
            return None  # generated (mind map, tag pages): never a wiki page
        if rel_path in self.skipped:
            return None  # already warned about once this run
        try:
            page = Page.load(rel_path, self.root_dir, self.tag_case)
        except PageReadError as exc:
            log.warning("skipping page that isn't UTF-8: %s", exc)
            self.skipped.append(rel_path)
            return None
        except FrontMatterError as exc:
            log.warning("skipping page with invalid front matter: %s", exc)
            self.skipped.append(rel_path)
            return None
        if is_generated(page.front_matter):
            return None  # e.g. a mind map left behind at an old location
        if page.locked and page.need_update:
            log.warning(
                "skipping locked page missing id/backlink/lock: %s "
                "(add them or unlock it)",
                rel_path,
            )
            self.skipped.append(rel_path)
            return None
        if self.index is not None:  # opened after populate
            page.resolve_links(self.index)
        self.pages_by_path[page.rel_path] = page
        return page

    def pages(self) -> list[Page]:
        return list(self.pages_by_path.values())

    def by_id(self, unique_id: str) -> Optional[Page]:
        return next(
            (
                p
                for p in self.pages_by_path.values()
                if p.unique_id == unique_id
            ),
            None,
        )

    def get_page(self, key: str) -> Optional[Page]:
        """Page by unique id or path, opening (and adding) it if needed.

        Returns None if the key matches no open page and no file on disk.
        Raises DuplicateIdError if a newly opened page reuses an open id.
        """
        page = self.by_id(key)
        if page:
            return page
        rel_path = format_rel_path(key, self.root_dir)
        if rel_path in self.pages_by_path:
            return self.pages_by_path[rel_path]
        if not Path(format_abs_path(rel_path, self.root_dir)).is_file():
            return None
        page = self._open(rel_path)
        if page:
            self.check_ids()
        return page

    def links_on_disk(
        self, unique_ids: Optional[Iterable[str]] = None
    ) -> dict[str, dict[str, str]]:
        """{unique id: {link path: link title}} as found on disk."""
        wanted = set(unique_ids) if unique_ids else None
        return {
            page.unique_id: dict(page.links)
            for page in self.pages_by_path.values()
            if wanted is None or page.unique_id in wanted
        }

    def stamp_changed(self, stamp: str) -> None:
        """Set ``date:`` to ``stamp`` on every page that will be written."""
        for page in self.pages_by_path.values():
            if page.need_update and not page.locked:
                page.set_date(stamp)

    def save_updates(self, dry_run: bool = False) -> list[str]:
        """Write every page that needs it; return their paths."""
        changed = [
            p
            for p in self.pages_by_path.values()
            if p.need_update and not p.locked
        ]
        for page in changed:
            if dry_run:
                log.info("would update %s", page.rel_path)
            else:
                page.save_to_disk()
                log.info("updated %s", page.rel_path)
        return [page.rel_path for page in changed]

    def check_ids(self) -> None:
        """Raise DuplicateIdError listing every id used by 2+ pages."""
        check_unique_ids(
            (page.unique_id, page.rel_path)
            for page in self.pages_by_path.values()
        )

    def _checked_type(self, page: Page) -> Optional[str]:
        """The page's type if it is in ``page_types``; else warn and None."""
        page_type = page.page_type
        if page_type is None or page_type in self.page_types:
            return page_type
        log.warning(
            "unknown type %r in %s; allowed: %s",
            page_type,
            page.rel_path,
            ", ".join(self.page_types),
        )
        return None

    def validate(self, page_db: PageDB) -> dict[str, str]:
        """Bring md_tracker in line with the open pages. Returns {wiki path:
        old title} for pages whose (set) title changed."""
        renamed = {}
        for page in self.pages_by_path.values():
            rows = page_db.pull_md([page.unique_id])
            row = rows[0] if rows else None
            page_type = self._checked_type(page)
            title = _text(page.front_matter.get("title"))
            if row and row["title"] and title and row["title"] != title:
                renamed[page.rel_path] = row["title"]
            if row is None or _row_differs(row, page, page_type, page_db):
                page_db.update_md(
                    page.unique_id,
                    page.rel_path,
                    _text(page.front_matter.get("title")),
                    _text(page.front_matter.get("dateCreated")),
                    page.tags,
                    page_type,
                    _text(page.front_matter.get("date")),
                )
            elif _counts_differ(row, page):
                page_db.add_counts([page.unique_id])
        return renamed


def _row_differs(
    row: dict[str, Any], page: Page, page_type: Optional[str], page_db: PageDB
) -> bool:
    return (
        row["file_path"] != page.rel_path
        or row["title"] != _text(page.front_matter.get("title"))
        or row["type"] != page_type
        or row["edit_date"] != _text(page.front_matter.get("date"))
        or page_db.pull_tags(page.unique_id) != page.tags
    )


def _counts_differ(row: dict[str, Any], page: Page) -> bool:
    return row["links_nbr"] != page.links_count() or row[
        "backlinks_nbr"
    ] != page.links_count(backlinks=True)
