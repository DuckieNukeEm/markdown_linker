"""Entry point: run one cross-linking pass over a wiki."""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Optional

from backlinks.book import Book, DuplicateIdError
from backlinks.sql import PageDB, SQLlite
from backlinks.utils import format_abs_path, format_rel_path, list_files
from backlinks.weave import (
    DEFAULT_BACKLINK_FILE_TYPES,
    remove_md,
    remove_strand,
    validate_book,
    weave,
)

log = logging.getLogger(__name__)

HTML_TYPES = (".html", ".htm")


def _default_files(root: str, types: Sequence[str]) -> list[str]:
    wants_html = any(t in HTML_TYPES for t in types)
    return list_files(root, root, is_markdown=True, is_html=wants_html)


def _modified_after(path: str, root: str, cutoff: datetime) -> bool:
    file = Path(format_abs_path(format_rel_path(path, root), root))
    return file.is_file() and file.stat().st_mtime > cutoff.timestamp()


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
    (default: every page under root); with CHANGE_ONLY, only those modified
    after PageDB.last_update() (all of them if the database is empty).
    """
    if validate_database:
        return _default_files(root, types)
    files = list(markdown_list or []) or _default_files(root, types)
    cutoff = page_db.last_update() if change_only else None
    if cutoff is None:
        return files
    changed = [f for f in files if _modified_after(f, root, cutoff)]
    log.info(
        "%d of %d page(s) changed since %s", len(changed), len(files), cutoff
    )
    return changed


def run(
    root_dir: str,
    db_path: str,
    markdown_list: Optional[Sequence[str]] = None,
    validate_database: bool = False,
    deleted_list: Optional[Sequence[str]] = None,
    backlink_file_types: Sequence[str] = DEFAULT_BACKLINK_FILE_TYPES,
    dry_run: bool = False,
    change_only: bool = False,
) -> list[str]:
    """Run one pass and return the wiki paths of pages that were (or, with
    ``dry_run``, would be) rewritten. Raises DuplicateIdError before any
    change if two pages share an id."""
    root = str(Path(root_dir).resolve())
    types = tuple(t.lower() for t in backlink_file_types)
    with SQLlite(db_path) as database:
        page_db = PageDB(database)
        page_db.save_config(
            {
                "ROOT_DIR": root,
                "SQLLIGHT_DB_PATH": str(db_path),
                "MARKDOWN_LIST": list(markdown_list or []),
                "VALIDATE_DATABASE": validate_database,
                "DELETED_LIST": list(deleted_list or []),
                "BACKLINK_FILE_TYPES": list(types),
                "DRY_RUN": dry_run,
                "CHANGE_ONLY": change_only,
            }
        )
        files = select_files(
            page_db, root, types, markdown_list, validate_database, change_only
        )
        book = Book(files, root)
        book.populate()
        book.check_ids()
        if validate_database:
            validate_book(book, page_db)
        if deleted_list:
            remove_strand(book, page_db, deleted_list)
            remove_md(page_db, deleted_list, root)
        book.validate(page_db)
        weave(book, page_db, types)
        book.validate(page_db)  # refresh counts after weave
        changed = book.save_updates(dry_run=dry_run)
        if not dry_run:
            page_db.stamp_last_update()  # last: after every file is written
            page_db.commit()
    return changed


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="backlinks", description="Cross-link a wiki of markdown files."
    )
    parser.add_argument("root_dir", help="wiki root directory ('/' in links)")
    parser.add_argument("db_path", help="absolute path of the SQLite database")
    parser.add_argument(
        "files", nargs="*", help="pages to process (default: all under root)"
    )
    parser.add_argument(
        "--validate-database",
        action="store_true",
        help="process every page and clean up pages that no longer exist",
    )
    parser.add_argument(
        "--deleted",
        nargs="+",
        default=[],
        metavar="PATH",
        help="pages that were deleted or moved away (old paths)",
    )
    parser.add_argument(
        "--types",
        nargs="+",
        default=list(DEFAULT_BACKLINK_FILE_TYPES),
        metavar="EXT",
        help="file types that may receive a backlinks section (default .md)",
    )
    parser.add_argument(
        "--change-only",
        action="store_true",
        help="only process pages modified since the last run "
        "(ignored with --validate-database)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="report what would change; write no files or database rows",
    )
    parser.add_argument(
        "-q", "--quiet", action="store_true", help="only report problems"
    )
    return parser


def cli(argv: Optional[Sequence[str]] = None) -> int:
    args = _parser().parse_args(argv)
    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    try:
        changed = run(
            args.root_dir,
            args.db_path,
            markdown_list=args.files,
            validate_database=args.validate_database,
            deleted_list=args.deleted,
            backlink_file_types=args.types,
            dry_run=args.dry_run,
            change_only=args.change_only,
        )
    except DuplicateIdError as exc:
        log.error("%s", exc)
        return 2
    verb = "would update" if args.dry_run else "updated"
    log.info("%s %d page(s)", verb, len(changed))
    return 0
