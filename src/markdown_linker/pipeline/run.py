"""One cross-linking pass over a wiki: ``run``.

Read ``run`` top to bottom: each step is one function, defined below it in
the order it is called. ``RunOptions`` holds everything a run needs besides
the wiki root and the database path; ``options_from`` builds one from
resolved settings.
"""

from __future__ import annotations

import dataclasses
import logging
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from markdown_linker.book import Book
from markdown_linker.config.settings import (
    CHANGE_ONLY_KEY,
    CONTEXT_KEY,
    DB_KEY,
    DEFAULT_TYPE_KEY,
    GROUP_KEY,
    MINDMAP_KEY,
    PAGE_TYPES_KEY,
    PROPAGATE_KEY,
    TAG_CASE_KEY,
    TAG_PAGES_KEY,
    TYPE_CHECK_KEY,
    TYPES_KEY,
)
from markdown_linker.generated.mind_map import write_mind_map
from markdown_linker.generated.tag_pages import write_tag_pages
from markdown_linker.markdown.edits.titles import propagate_titles
from markdown_linker.pipeline.dry_run import DryRunReport, fill_report, snapshot
from markdown_linker.pipeline.page_type import Ask, assign_types, untyped
from markdown_linker.sql import PageDB, SQLite
from markdown_linker.sync import (
    DEFAULT_BACKLINK_FILE_TYPES,
    remove_links_of_deleted_pages,
    remove_md,
    sync_links,
    validate_book,
)
from markdown_linker.sync.decorate import decorate_backlinks, open_link_targets
from markdown_linker.utils import format_abs_path, format_rel_path, list_files
from markdown_linker.utils.paths import wants_html
from markdown_linker.yaml import DEFAULT_PAGE_TYPES, wikijs_time

# The log name stays "markdown_linker.main": it is part of the output.
log = logging.getLogger("markdown_linker.main")


@dataclasses.dataclass(frozen=True)
class RunOptions:
    """Everything a run needs besides the wiki root and the DB path.

    Each field is also recorded in config under LAST_RUN (name upper-cased),
    so adding a field here is all it takes to record it.
    """

    markdown_list: Optional[Sequence[str]] = None  # None: every page
    validate_database: bool = False
    deleted_list: Sequence[str] = ()
    backlink_file_types: Sequence[str] = DEFAULT_BACKLINK_FILE_TYPES
    dry_run: bool = False
    change_only: bool = False
    tag_case: str = "keep"
    page_types: Sequence[str] = DEFAULT_PAGE_TYPES
    mindmap_page_loc: Optional[str] = None  # wiki path; None: no mind map
    default_type: Optional[str] = None  # for pages with no type
    type_check: bool = False  # True: ask for (or require) a type
    propagate_titles: bool = False
    backlink_context: bool = False
    backlink_group_by_type: bool = False
    tag_pages_dir: Optional[str] = None  # wiki path; None: no tag pages

    def as_config(self) -> dict[str, Any]:
        """{FIELD_NAME: value} with sequences as lists (JSON-friendly)."""
        return {
            field.name.upper(): _jsonable(getattr(self, field.name))
            for field in dataclasses.fields(self)
        }


def _jsonable(value: Any) -> Any:
    return list(value) if isinstance(value, (list, tuple)) else value


def options_from(settings: dict, **run_flags: Any) -> RunOptions:
    """RunOptions from resolved settings; ``run_flags`` override them."""
    options = RunOptions(
        backlink_file_types=tuple(settings[TYPES_KEY]),
        change_only=settings[CHANGE_ONLY_KEY],
        tag_case=settings[TAG_CASE_KEY],
        page_types=tuple(settings[PAGE_TYPES_KEY]),
        mindmap_page_loc=settings[MINDMAP_KEY],
        default_type=settings[DEFAULT_TYPE_KEY],
        type_check=settings[TYPE_CHECK_KEY],
        propagate_titles=settings[PROPAGATE_KEY],
        backlink_context=settings[CONTEXT_KEY],
        backlink_group_by_type=settings[GROUP_KEY],
        tag_pages_dir=settings[TAG_PAGES_KEY],
    )
    return dataclasses.replace(options, **run_flags)


def run(
    root_dir: str,
    db_path: str,
    options: RunOptions = RunOptions(),
    *,
    report: Optional[DryRunReport] = None,
    ask: Optional[Ask] = None,
) -> list[str]:
    """Run one pass and return the wiki paths of pages that were (or, with
    ``options.dry_run``, would be) rewritten. Raises DuplicateIdError before
    any change if two pages share an id. With ``dry_run`` and ``report``,
    fills ``report`` with what would change in pages and tables.

    Untyped pages get a type before anything is written (see
    ``page_type.assign_types``); ``ask`` prompts for one, and without it
    MissingTypeError is raised and nothing changes."""
    root = str(Path(root_dir).resolve())
    types = tuple(t.lower() for t in options.backlink_file_types)
    wants_report = options.dry_run and report is not None
    with SQLite(db_path, in_memory=options.dry_run) as database:
        page_db = PageDB(database)
        _record_last_run(page_db, root, db_path, options, types)
        before = snapshot(database) if wants_report else {}
        book = _open_book(
            page_db, root, types, options, generated_paths(options, root)
        )
        _check_types(book, options, ask, report)
        if options.validate_database:
            validate_book(book, page_db)
        if options.deleted_list:
            # remove_links_of_deleted_pages needs the deleted pages' md_tracker rows: run first.
            remove_links_of_deleted_pages(book, page_db, options.deleted_list)
            remove_md(page_db, options.deleted_list, root)
        _link_pages(book, page_db, options, types)
        book.stamp_changed(wikijs_time(_now()))  # pages about to be rewritten
        book.validate(page_db)  # refresh counts and edit_date after sync_links
        changed = book.save_updates(dry_run=options.dry_run)
        generated = _write_generated(page_db, root, options)
        changed += list(generated)
        if wants_report:  # before the connection closes and rolls back
            fill_report(
                report, book, changed, generated, before, snapshot(database)
            )
        if not options.dry_run:
            page_db.stamp_last_update()  # last: after every file is written
            page_db.commit()
    _log_summary(book, changed, options.dry_run)
    return changed


def _record_last_run(
    page_db: PageDB,
    root: str,
    db_path: str,
    options: RunOptions,
    types: Sequence[str],
) -> None:
    last_run = {"ROOT_DIR": root, DB_KEY: str(db_path)}
    last_run.update(options.as_config())
    last_run["BACKLINK_FILE_TYPES"] = list(types)
    page_db.save_config({"LAST_RUN": last_run})


def _open_book(
    page_db: PageDB,
    root: str,
    types: Sequence[str],
    options: RunOptions,
    excluded: Sequence[str],
) -> Book:
    """Select and open this run's pages; stop on duplicate ids."""
    files = select_files(
        page_db,
        root,
        types,
        options.markdown_list,
        options.validate_database,
        options.change_only,
    )
    book = Book(
        files,
        root,
        tag_case=options.tag_case,
        page_types=options.page_types,
        excluded=excluded,
        titles={r["file_path"]: r["title"] for r in page_db.pull_md()},
    )
    book.populate()
    book.check_ids()
    return book


def _check_types(
    book: Book,
    options: RunOptions,
    ask: Optional[Ask],
    report: Optional[DryRunReport],
) -> None:
    """Type the untyped pages. A dry run never asks or fails: it lists
    them in ``report`` (a default type is still applied, to show it)."""
    if options.dry_run and not options.default_type:
        if report is not None and options.type_check:
            report.untyped.extend(p.rel_path for p in untyped(book.pages()))
        return
    assign_types(
        book.pages(),
        options.page_types,
        default=options.default_type,
        check=options.type_check,
        ask=ask,
    )


def _link_pages(
    book: Book, page_db: PageDB, options: RunOptions, types: Sequence[str]
) -> None:
    """Track the open pages, then sync_links links and backlinks."""
    decorated = options.backlink_context or options.backlink_group_by_type
    if decorated:
        open_link_targets(book, types)
    renamed = book.validate(page_db)
    if options.propagate_titles:
        propagate_titles(book, page_db, renamed)
    sync_links(book, page_db, types)
    decorate_backlinks(
        book,
        page_db,
        options.backlink_context,
        options.backlink_group_by_type,
    )


def _write_generated(
    page_db: PageDB, root: str, options: RunOptions
) -> dict[str, str]:
    """Write the mind map and tag pages; {wiki path: what happened}."""
    generated = {}
    map_page = options.mindmap_page_loc
    if map_page:
        map_page = format_rel_path(map_page, root)
        if write_mind_map(page_db, root, map_page, options.dry_run):
            generated[map_page] = "~ mind map regenerated"
    if options.tag_pages_dir:
        folder = format_rel_path(options.tag_pages_dir, root)
        generated.update(
            write_tag_pages(page_db, root, folder, options.dry_run)
        )
    return generated


def _log_summary(book: Book, changed: Sequence[str], dry_run: bool) -> None:
    """One line on what changed; skipped pages also as a WARNING (-q)."""
    pages = [p for p in book.pages() if not p.locked]
    added = sum(len(set(p.backlinks) - p.start_backlinks) for p in pages)
    removed = sum(len(p.start_backlinks - set(p.backlinks)) for p in pages)
    typed = sum(1 for p in pages if p.start_type is None and p.page_type)
    log.info(
        "%s %d page(s): +%d backlinks, -%d removed, %d re-typed, %d skipped",
        "would update" if dry_run else "updated",
        len(changed),
        added,
        removed,
        typed,
        len(book.skipped),
    )
    if book.skipped:
        log.warning(
            "%d page(s) skipped (see warnings above)", len(book.skipped)
        )


def generated_paths(options: RunOptions, root: str) -> tuple[str, ...]:
    """Wiki paths of the mind map page and tag page folder, if set."""
    paths = (options.mindmap_page_loc, options.tag_pages_dir)
    return tuple(format_rel_path(p, root) for p in paths if p)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def select_files(
    page_db: PageDB,
    root: str,
    types: Sequence[str],
    markdown_list: Optional[Sequence[str]] = None,
    validate_database: bool = False,
    change_only: bool = False,
) -> list[str]:
    """Pages to open for this run.

    VALIDATE_DATABASE: every page under root. Otherwise ``markdown_list``
    (None: every page under root); with CHANGE_ONLY, only those modified
    after PageDB.last_update() (all of them if the database is empty).
    """
    if validate_database:
        return _default_files(root, types)
    files = (
        _default_files(root, types)
        if markdown_list is None
        else list(markdown_list)
    )
    cutoff = page_db.last_update() if change_only else None
    if cutoff is None:
        return files
    changed = [f for f in files if _modified_after(f, root, cutoff)]
    log.info(
        "%d of %d page(s) changed since %s", len(changed), len(files), cutoff
    )
    return changed


def _default_files(root: str, types: Sequence[str]) -> list[str]:
    return list_files(root, root, is_markdown=True, is_html=wants_html(types))


def _modified_after(path: str, root: str, cutoff: datetime) -> bool:
    file = Path(format_abs_path(format_rel_path(path, root), root))
    return file.is_file() and file.stat().st_mtime > cutoff.timestamp()
