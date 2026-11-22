"""Entry point: run one cross-linking pass over a wiki."""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Optional

from backlinks.book import Book, DuplicateIdError
from backlinks.settings import (
    CHANGE_ONLY_KEY,
    DB_KEY,
    DOTFILE,
    HELP_TEXT,
    PAGE_TYPES_KEY,
    ROOT_KEY,
    TAG_CASE_KEY,
    TYPES_KEY,
    SettingsError,
    check_not_reserved,
    find_dotfile,
    load_dotfile,
    parse_assignments,
    resolve,
)
from backlinks.sql import PageDB, SQLlite
from backlinks.utils import format_abs_path, format_rel_path, list_files
from backlinks.weave import (
    DEFAULT_BACKLINK_FILE_TYPES,
    remove_md,
    remove_strand,
    validate_book,
    weave,
)
from backlinks.yaml import DEFAULT_PAGE_TYPES, TAG_CASES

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
    tag_case: str = "keep",
    page_types: Sequence[str] = DEFAULT_PAGE_TYPES,
) -> list[str]:
    """Run one pass and return the wiki paths of pages that were (or, with
    ``dry_run``, would be) rewritten. Raises DuplicateIdError before any
    change if two pages share an id."""
    root = str(Path(root_dir).resolve())
    types = tuple(t.lower() for t in backlink_file_types)
    with SQLlite(db_path) as database:
        page_db = PageDB(database)
        last_run = {
            "ROOT_DIR": root,
            "SQLLIGHT_DB_PATH": str(db_path),
            "MARKDOWN_LIST": list(markdown_list or []),
            "VALIDATE_DATABASE": validate_database,
            "DELETED_LIST": list(deleted_list or []),
            "BACKLINK_FILE_TYPES": list(types),
            "DRY_RUN": dry_run,
            "CHANGE_ONLY": change_only,
            "TAG_CASE": tag_case,
            "PAGE_TYPES": list(page_types),
        }
        page_db.save_config({"LAST_RUN": last_run})
        files = select_files(
            page_db, root, types, markdown_list, validate_database, change_only
        )
        book = Book(files, root, tag_case=tag_case, page_types=page_types)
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
        prog="backlinks",
        description="Cross-link a wiki of markdown files.",
        epilog=HELP_TEXT,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "files", nargs="*", help="pages to process (default: all under root)"
    )
    parser.add_argument("--root", help="wiki root directory ('/' in links)")
    parser.add_argument("--db", help="path of the SQLite database")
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
        metavar="EXT",
        help="file types that may receive a backlinks section (default .md)",
    )
    parser.add_argument(
        "--change-only",
        action="store_true",
        default=None,
        help="only process pages modified since the last run "
        "(ignored with --validate-database)",
    )
    parser.add_argument(
        "--tag-case",
        choices=TAG_CASES,
        help="recase tags in the DB and in pages that are read (default keep)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="report what would change; write no files or database rows",
    )
    parser.add_argument(
        "--config",
        nargs="+",
        default=[],
        metavar="KEY=VALUE",
        help="store settings in the DB's config table, then exit",
    )
    parser.add_argument(
        "--del-config",
        nargs="+",
        default=[],
        metavar="KEY",
        help="delete settings from the DB's config table, then exit",
    )
    parser.add_argument(
        "-q", "--quiet", action="store_true", help="only report problems"
    )
    return parser


def setup_logging(quiet: bool) -> None:
    logging.basicConfig(
        level=logging.WARNING if quiet else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )


def locate(db_flag: Optional[str], start: Path) -> tuple[dict, str]:
    """The nearest .backlinks (or {}) and the DB path: --db, then .backlinks."""
    found = find_dotfile(start)
    dotfile = load_dotfile(found) if found else {}
    db_path = db_flag or dotfile.get(DB_KEY)
    if not db_path:
        raise SettingsError(
            f"no database: pass --db or create {DOTFILE} with {DB_KEY}"
        )
    return dotfile, str(Path(db_path).expanduser().resolve())


def load_settings(cli_values: dict, dotfile: dict, db_path: str) -> dict:
    """Resolved settings; ROOT_DIR is required."""
    with SQLlite(db_path) as database:
        db_config = PageDB(database).load_config()
    settings = resolve(cli_values, dotfile, db_config)
    if not settings.get(ROOT_KEY):
        raise SettingsError(f"no wiki root: pass --root or set {ROOT_KEY}")
    return settings


def edit_config(
    db_path: str, sets: dict, deletes: Sequence[str], dotfile: dict
) -> None:
    """Apply --del-config, then --config, to the config table."""
    check_not_reserved([*sets, *deletes])
    with SQLlite(db_path) as database:
        page_db = PageDB(database)
        removed = page_db.delete_config(deletes)
        page_db.save_config(sets)
        page_db.commit()
    for key in deletes:
        log.info("%s %s", "deleted" if key in removed else "not set:", key)
    for key, value in sets.items():
        log.info("stored %s = %r", key, value)
        if key in dotfile:
            log.warning(
                "%s is also set in %s, which takes precedence", key, DOTFILE
            )


def cli(argv: Optional[Sequence[str]] = None) -> int:
    args = _parser().parse_args(argv)
    setup_logging(args.quiet)
    try:
        dotfile, db_path = locate(args.db, Path.cwd())
        if args.config or args.del_config:
            sets = parse_assignments(args.config)
            edit_config(db_path, sets, args.del_config, dotfile)
            return 0
        settings = load_settings(
            {
                ROOT_KEY: args.root,
                TYPES_KEY: args.types,
                CHANGE_ONLY_KEY: args.change_only,
                TAG_CASE_KEY: args.tag_case,
            },
            dotfile,
            db_path,
        )
        changed = run(
            settings[ROOT_KEY],
            db_path,
            markdown_list=args.files,
            validate_database=args.validate_database,
            deleted_list=args.deleted,
            backlink_file_types=settings[TYPES_KEY],
            dry_run=args.dry_run,
            change_only=settings[CHANGE_ONLY_KEY],
            tag_case=settings[TAG_CASE_KEY],
            page_types=settings[PAGE_TYPES_KEY],
        )
    except SettingsError as exc:
        log.error("%s", exc)
        return 1
    except DuplicateIdError as exc:
        log.error("%s", exc)
        return 2
    verb = "would update" if args.dry_run else "updated"
    log.info("%s %d page(s)", verb, len(changed))
    return 0
