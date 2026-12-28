"""Entry point: run one cross-linking pass over a wiki.

``run`` is the pipeline (see the README's "Code map" for the steps);
``cli`` turns command-line flags and settings into a ``run`` call.
"""

from __future__ import annotations

import argparse
import dataclasses
import logging
import sys
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from markdown_linker.book import Book, DuplicateIdError
from markdown_linker.dry_run import DryRunReport, fill_report
from markdown_linker.dry_run import render as render_report
from markdown_linker.dry_run import snapshot
from markdown_linker.mind_map import wikijs_snippet, write_mind_map
from markdown_linker.move import MoveError, apply_move, plan_move, wiki_path
from markdown_linker.page_type import (
    Ask,
    MissingTypeError,
    assign_types,
    prompt_type,
    untyped,
)
from markdown_linker.report import ReportError
from markdown_linker.report import render as render_health
from markdown_linker.report import report as health_report
from markdown_linker.settings import (
    CHANGE_ONLY_KEY,
    DB_KEY,
    DEFAULT_TYPE_KEY,
    HELP_TEXT,
    IGNORE_TYPE_CHECK_KEY,
    MINDMAP_KEY,
    PAGE_TYPES_KEY,
    ROOT_KEY,
    TAG_CASE_KEY,
    TYPES_KEY,
    SettingsError,
    edit_config,
    load_settings,
    locate,
    parse_assignments,
)
from markdown_linker.sql import PageDB, SQLite
from markdown_linker.utils import format_abs_path, format_rel_path, list_files
from markdown_linker.utils.paths import wants_html
from markdown_linker.weave import (
    DEFAULT_BACKLINK_FILE_TYPES,
    remove_md,
    remove_strand,
    validate_book,
    weave,
)
from markdown_linker.yaml import DEFAULT_PAGE_TYPES, TAG_CASES, wikijs_time

log = logging.getLogger(__name__)


@dataclasses.dataclass(frozen=True)
class RunOptions:
    """Everything a run needs besides the wiki root and the DB path.

    Each field is also recorded in config under LAST_RUN (name upper-cased),
    so adding a field here is all it takes to record it.
    """

    markdown_list: Sequence[str] = ()
    validate_database: bool = False
    deleted_list: Sequence[str] = ()
    backlink_file_types: Sequence[str] = DEFAULT_BACKLINK_FILE_TYPES
    dry_run: bool = False
    change_only: bool = False
    tag_case: str = "keep"
    page_types: Sequence[str] = DEFAULT_PAGE_TYPES
    mindmap_page_loc: Optional[str] = None  # wiki path; None: no mind map
    default_type: Optional[str] = None  # for pages with no type
    ignore_type_check: bool = False  # True: leave untyped pages alone

    def as_config(self) -> dict[str, Any]:
        """{FIELD_NAME: value} with sequences as lists (JSON-friendly)."""
        return {
            field.name.upper(): _jsonable(getattr(self, field.name))
            for field in dataclasses.fields(self)
        }


def _jsonable(value: Any) -> Any:
    return list(value) if isinstance(value, (list, tuple)) else value


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _default_files(root: str, types: Sequence[str]) -> list[str]:
    return list_files(root, root, is_markdown=True, is_html=wants_html(types))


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
    map_page: Optional[str],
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
        excluded=(map_page,) if map_page else (),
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
        if report is not None and not options.ignore_type_check:
            report.untyped.extend(p.rel_path for p in untyped(book.pages()))
        return
    assign_types(
        book.pages(),
        options.page_types,
        default=options.default_type,
        ignore=options.ignore_type_check,
        ask=ask,
    )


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
    map_page = options.mindmap_page_loc and format_rel_path(
        options.mindmap_page_loc, root
    )
    wants_report = options.dry_run and report is not None
    with SQLite(db_path, in_memory=options.dry_run) as database:
        page_db = PageDB(database)
        _record_last_run(page_db, root, db_path, options, types)
        before = snapshot(database) if wants_report else {}
        book = _open_book(page_db, root, types, options, map_page)
        _check_types(book, options, ask, report)
        if options.validate_database:
            validate_book(book, page_db)
        if options.deleted_list:
            # remove_strand needs the deleted pages' md_tracker rows: run first.
            remove_strand(book, page_db, options.deleted_list)
            remove_md(page_db, options.deleted_list, root)
        book.validate(page_db)
        weave(book, page_db, types)
        book.stamp_changed(wikijs_time(_now()))  # pages about to be rewritten
        book.validate(page_db)  # refresh counts and edit_date after weave
        changed = book.save_updates(dry_run=options.dry_run)
        if map_page and write_mind_map(
            page_db, root, map_page, options.dry_run
        ):
            changed.append(map_page)
        if wants_report:  # before the connection closes and rolls back
            fill_report(
                report, book, changed, map_page, before, snapshot(database)
            )
        if not options.dry_run:
            page_db.stamp_last_update()  # last: after every file is written
            page_db.commit()
    _log_summary(book, changed, options.dry_run)
    return changed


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


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="markdown_linker",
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
        action=argparse.BooleanOptionalAction,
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
        "--mindmap-page-loc",
        "--MINDMAP_PAGE_LOC",
        dest="mindmap_page_loc",
        metavar="PATH",
        help="write the mind map page here (.md, relative to ROOT_DIR); "
        "default MINDMAP_PAGE_LOC, none if unset",
    )
    parser.add_argument(
        "--wikijs-snippet",
        action="store_true",
        help="print the mind map viewer for Wiki.js Head HTML, then exit",
    )
    type_check = parser.add_mutually_exclusive_group()
    type_check.add_argument(
        "--default-type",
        metavar="TYPE",
        help="give pages with no type this type (one of PAGE_TYPES)",
    )
    type_check.add_argument(
        "--ignore-type-check",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="do not ask for (or require) a type on untyped pages",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="show which pages and table rows would change; write nothing",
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


def _interactive() -> bool:
    """Is someone at a terminal to answer the type prompt?"""
    return sys.stdin.isatty() and sys.stderr.isatty()


def options_from(settings: dict, **run_flags: Any) -> RunOptions:
    """RunOptions from resolved settings; ``run_flags`` override them."""
    options = RunOptions(
        backlink_file_types=tuple(settings[TYPES_KEY]),
        change_only=settings[CHANGE_ONLY_KEY],
        tag_case=settings[TAG_CASE_KEY],
        page_types=tuple(settings[PAGE_TYPES_KEY]),
        mindmap_page_loc=settings[MINDMAP_KEY],
        default_type=settings[DEFAULT_TYPE_KEY],
        ignore_type_check=settings[IGNORE_TYPE_CHECK_KEY],
    )
    return dataclasses.replace(options, **run_flags)


def _move_cli(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="markdown_linker move",
        description="Move a page and rewrite every link to it.",
    )
    parser.add_argument("old", help="the page to move (wiki or file path)")
    parser.add_argument("new", help="where to move it (.md)")
    parser.add_argument("--root", help="wiki root directory ('/' in links)")
    parser.add_argument("--db", help="path of the SQLite database")
    parser.add_argument(
        "--dry-run", action="store_true", help="show what would change"
    )
    parser.add_argument(
        "-q", "--quiet", action="store_true", help="only report problems"
    )
    args = parser.parse_args(argv)
    setup_logging(args.quiet)
    try:
        dotfile, db_path = locate(args.db, Path.cwd())
        settings = load_settings({ROOT_KEY: args.root}, dotfile, db_path)
        root = Path(settings[ROOT_KEY]).resolve()
        old = wiki_path(args.old, root, must_exist=True)
        new = wiki_path(args.new, root, must_exist=False)
        rewrites, locked = plan_move(root, old, new)
    except (SettingsError, MoveError) as exc:
        log.error("%s", exc)
        return 1
    counts = (
        f"{sum(r.links for r in rewrites)} link(s) in {len(rewrites)} page(s)"
    )
    if args.dry_run:
        print(f"would move {old} -> {new}; would rewrite {counts}")
        for rewrite in rewrites:
            print(f"  {rewrite.path}: {rewrite.links} link(s)")
        return 0
    apply_move(root, old, new, rewrites)
    print(f"moved {old} -> {new}; rewrote {counts}")
    # Like the hook for a rename: old path deleted; the new path and every
    # page that linked to it read (locked ones too, to drop stale backlinks).
    edited = [r.path for r in rewrites if r.path != old] + locked
    run(
        str(root),
        db_path,
        options_from(
            settings,
            markdown_list=(new, *edited),
            deleted_list=(old,),
            ignore_type_check=True,
        ),
    )
    return 0


def _report_cli(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="markdown_linker report",
        description="List broken links, pages with no links, tags that "
        "differ only by case, and untyped pages. Read-only.",
    )
    parser.add_argument("--db", help="path of the SQLite database")
    args = parser.parse_args(argv)
    setup_logging(False)
    try:
        _, db_path = locate(args.db, Path.cwd())
        print(render_health(health_report(db_path)))
    except (SettingsError, ReportError) as exc:
        log.error("%s", exc)
        return 1
    return 0


# ``markdown_linker <command> ...``; page arguments are .md paths, so no clash.
COMMANDS = {"report": _report_cli, "move": _move_cli}


def cli(argv: Optional[Sequence[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in COMMANDS:
        return COMMANDS[argv[0]](argv[1:])
    args = _parser().parse_args(argv)
    setup_logging(args.quiet)
    if args.wikijs_snippet:
        print(wikijs_snippet(), end="")  # stdout is the product: no logging
        return 0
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
                MINDMAP_KEY: args.mindmap_page_loc,
                DEFAULT_TYPE_KEY: args.default_type,
                IGNORE_TYPE_CHECK_KEY: args.ignore_type_check,
            },
            dotfile,
            db_path,
        )
        options = options_from(
            settings,
            markdown_list=tuple(args.files),
            validate_database=args.validate_database,
            deleted_list=tuple(args.deleted),
            dry_run=args.dry_run,
        )
        report = DryRunReport() if args.dry_run else None
        ask = prompt_type if _interactive() else None
        run(settings[ROOT_KEY], db_path, options, report=report, ask=ask)
    except SettingsError as exc:
        log.error("%s", exc)
        return 1
    except DuplicateIdError as exc:
        log.error("%s", exc)
        return 2
    except MissingTypeError as exc:
        log.error("%s", exc)  # errors show even with -q
        return 3
    if report is not None:
        # stdout is the product: shown even with -q
        print(render_report(report))
    return 0
