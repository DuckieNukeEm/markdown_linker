"""Entry point: run one cross-linking pass over a wiki.

``run`` is the pipeline (see the README's "Code map" for the steps);
``cli`` turns command-line flags and settings into a ``run`` call.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import logging
import sys
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from importlib import import_module
from pathlib import Path
from typing import Any, Optional

from markdown_linker.book import Book, DuplicateIdError
from markdown_linker.dry_run import DryRunReport, fill_report
from markdown_linker.dry_run import render as render_report
from markdown_linker.dry_run import snapshot
from markdown_linker.install import (
    InstallError,
    git_top,
    install_action,
    install_hook,
    write_dotfile,
)
from markdown_linker.mind_map import wikijs_snippet, write_mind_map
from markdown_linker.page_type import (
    Ask,
    MissingTypeError,
    assign_types,
    prompt_type,
    untyped,
)
from markdown_linker.report import CHECKS, ReportError, as_json, failing
from markdown_linker.report import render as render_health
from markdown_linker.report import report as health_report
from markdown_linker.settings import (
    CHANGE_ONLY_KEY,
    CONTEXT_KEY,
    DB_KEY,
    DEFAULT_TYPE_KEY,
    DOTFILE,
    GROUP_KEY,
    HELP_TEXT,
    MINDMAP_KEY,
    PAGE_TYPES_KEY,
    PROPAGATE_KEY,
    ROOT_KEY,
    TAG_CASE_KEY,
    TAG_PAGES_KEY,
    TYPE_CHECK_KEY,
    TYPES_KEY,
    SettingsError,
    check_keys,
    edit_config,
    edit_dotfile,
    find_dotfile,
    load_settings,
    locate,
    parse_assignments,
    read_db_config,
    read_dotfile,
    resolve,
    sources,
)
from markdown_linker.sql import PageDB, SQLite
from markdown_linker.tag_pages import write_tag_pages
from markdown_linker.titles import propagate_titles
from markdown_linker.utils import format_abs_path, format_rel_path, list_files
from markdown_linker.utils.paths import wants_html, wiki_path
from markdown_linker.weave import (
    DEFAULT_BACKLINK_FILE_TYPES,
    remove_md,
    remove_strand,
    validate_book,
    weave,
)
from markdown_linker.weave.decorate import decorate_backlinks, open_link_targets
from markdown_linker.yaml import DEFAULT_PAGE_TYPES, TAG_CASES, wikijs_time

log = logging.getLogger(__name__)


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


def _generated_paths(options: RunOptions, root: str) -> tuple[str, ...]:
    """Wiki paths of the mind map page and tag page folder, if set."""
    paths = (options.mindmap_page_loc, options.tag_pages_dir)
    return tuple(format_rel_path(p, root) for p in paths if p)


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
            page_db, root, types, options, _generated_paths(options, root)
        )
        _check_types(book, options, ask, report)
        if options.validate_database:
            validate_book(book, page_db)
        if options.deleted_list:
            # remove_strand needs the deleted pages' md_tracker rows: run first.
            remove_strand(book, page_db, options.deleted_list)
            remove_md(page_db, options.deleted_list, root)
        _link_pages(book, page_db, options, types)
        book.stamp_changed(wikijs_time(_now()))  # pages about to be rewritten
        book.validate(page_db)  # refresh counts and edit_date after weave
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


def _link_pages(
    book: Book, page_db: PageDB, options: RunOptions, types: Sequence[str]
) -> None:
    """Track the open pages, then weave links and backlinks."""
    decorated = options.backlink_context or options.backlink_group_by_type
    if decorated:
        open_link_targets(book, types)
    renamed = book.validate(page_db)
    if options.propagate_titles:
        propagate_titles(book, page_db, renamed)
    weave(book, page_db, types)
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
        dest="mindmap_page_loc",
        metavar="PATH",
        help="write the mind map page here (.md, relative to ROOT_DIR); "
        "default MINDMAP_PAGE_LOC, none if unset",
    )
    parser.add_argument(
        "--default-type",
        metavar="TYPE",
        help="give pages with no type this type (one of PAGE_TYPES)",
    )
    parser.add_argument(
        "--type-check",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="ask for (or, with no terminal, require) a type on untyped "
        "pages (default TYPE_CHECK, false)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="show which pages and table rows would change; write nothing",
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
        type_check=settings[TYPE_CHECK_KEY],
        propagate_titles=settings[PROPAGATE_KEY],
        backlink_context=settings[CONTEXT_KEY],
        backlink_group_by_type=settings[GROUP_KEY],
        tag_pages_dir=settings[TAG_PAGES_KEY],
    )
    return dataclasses.replace(options, **run_flags)


REPORT_CHECKS = {key.replace("_", "-"): key for key, _, _ in CHECKS}


def _check_names(value: str) -> list[str]:
    """'broken,case-tags' -> ['broken', 'case_tags']; argparse error if bad."""
    names = [n.strip() for n in value.split(",") if n.strip()]
    bad = [n for n in names if n not in REPORT_CHECKS]
    if bad or not names:
        raise argparse.ArgumentTypeError(
            f"{value!r}: choose from {', '.join(REPORT_CHECKS)}"
        )
    return [REPORT_CHECKS[n] for n in names]


def _report_cli(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="markdown_linker report",
        description="List broken links, pages with no links, tags that "
        "differ only by case, and untyped pages. Read-only, unless "
        "--refresh.",
    )
    parser.add_argument("--db", help="path of the SQLite database")
    parser.add_argument(
        "--json",
        action="store_true",
        help="print {" + ", ".join(f'"{k}": [...]' for k, _, _ in CHECKS) + "}",
    )
    parser.add_argument(
        "--fail-on",
        nargs="+",
        type=_check_names,
        default=[],
        metavar="CHECK",
        help="exit 4 if any of these finds something: "
        + ", ".join(REPORT_CHECKS)
        + " (space- or comma-separated)",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="run over every page first (a normal run with your settings)",
    )
    args = parser.parse_args(argv)
    if args.refresh:
        code = cli([*(["--db", args.db] if args.db else []), "-q"])
        if code:
            return code
    setup_logging(False)
    try:
        _, db_path = locate(args.db, Path.cwd())
        sections = health_report(db_path)
    except (SettingsError, ReportError) as exc:
        log.error("%s", exc)
        return 1
    print(as_json(sections) if args.json else render_health(sections))
    failed = failing(sections, {k for names in args.fail_on for k in names})
    if failed:
        names = ", ".join(key.replace("_", "-") for key in failed)
        log.error("report --fail-on: %s found something", names)
        return 4
    return 0


def _config_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="markdown_linker config",
        description=f"Read or change settings: {DOTFILE} by default, the "
        "database's config table with --in-db.",
    )
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("get", help="print the value a run would use").add_argument(
        "key"
    )
    sub.add_parser("show", help="every setting and where it's from")
    for action, meta, text in (
        ("set", "KEY=VALUE", "store settings; values are parsed as YAML"),
        ("unset", "KEY", "remove settings"),
    ):
        edit = sub.add_parser(action, help=text)
        edit.add_argument("items", nargs="+", metavar=meta)
        edit.add_argument(
            "--in-db",
            action="store_true",
            help="change the database's config table, not " + DOTFILE,
        )
    for command in sub.choices.values():
        command.add_argument("--db", help="path of the SQLite database")
    return parser


def _show_value(value: Any) -> str:
    return json.dumps(value)


def _config_cli(argv: Sequence[str]) -> int:
    args = _config_parser().parse_args(argv)
    setup_logging(False)
    try:
        if args.action == "set" and not args.in_db:
            edit_dotfile(Path.cwd(), parse_assignments(args.items), [])
            return 0
        if args.action == "unset" and not args.in_db:
            edit_dotfile(Path.cwd(), {}, args.items)
            return 0
        dotfile, db_path = locate(args.db, Path.cwd())
        if args.action in ("set", "unset"):
            sets = parse_assignments(args.items) if args.action == "set" else {}
            unsets = args.items if args.action == "unset" else []
            edit_config(db_path, sets, unsets, dotfile)
            return 0
        _print_config(args, dotfile, db_path)
    except SettingsError as exc:
        log.error("%s", exc)
        return 1
    return 0


def _print_config(
    args: argparse.Namespace, dotfile: dict, db_path: str
) -> None:
    """``config get`` / ``config show``."""
    db_config = read_db_config(db_path)
    values = {**resolve({}, dotfile, db_config), DB_KEY: db_path}
    found = find_dotfile(Path.cwd())
    written = read_dotfile(found) if found else {}
    if args.action == "get":
        check_keys([args.key], "config get", sources({}, {}, {}))
        print(_show_value(values.get(args.key)))
        return
    for key, source in sources({DB_KEY: args.db}, written, db_config).items():
        print(f"{key} = {_show_value(values.get(key))}  (from {source})")


def _snippet_cli(argv: Sequence[str]) -> int:
    argparse.ArgumentParser(
        prog="markdown_linker snippet",
        description="Print the mind map viewer for Wiki.js Head HTML.",
    ).parse_args(argv)
    print(wikijs_snippet(), end="")  # stdout is the product: no logging
    return 0


def _init_cli(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="markdown_linker init",
        description=f"Set up a wiki: write {DOTFILE} (at the top of the git "
        "repository, else here), install the pre-commit hook, and run once "
        "over every page.",
    )
    parser.add_argument(
        "--root", default=".", help="wiki root (default: this folder)"
    )
    parser.add_argument(
        "--db",
        help="database path (default: .git/markdown_linker.db, or "
        "markdown_linker.db outside git)",
    )
    parser.add_argument("--no-hook", action="store_true", help="no git hook")
    parser.add_argument("--no-run", action="store_true", help="no first run")
    parser.add_argument(
        "--force", action="store_true", help=f"replace {DOTFILE} and the hook"
    )
    args = parser.parse_args(argv)
    setup_logging(False)
    top = git_top(Path.cwd())
    root = Path(args.root).resolve()
    db = Path(args.db).resolve() if args.db else None
    try:
        written = write_dotfile(top or Path.cwd(), root, db, args.force)
        if args.no_hook:
            pass
        elif top is None:
            log.warning("not a git repository: no hook installed")
        else:
            install_hook(top, args.force)
    except InstallError as exc:
        log.error("%s", exc)
        return 1
    if args.no_run:
        return 0
    db_path = (top or Path.cwd()) / written[DB_KEY]
    return cli(
        ["--validate-database", "--root", str(root), "--db", str(db_path)]
    )


def _hook_cli(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="markdown_linker hook",
        description="Install the git pre-commit hook, or a GitHub Action.",
    )
    sub = parser.add_subparsers(dest="action", required=True)
    install = sub.add_parser(
        "install", help="write .git/hooks/pre-commit (or the GitHub Action)"
    )
    install.add_argument(
        "--github-action",
        action="store_true",
        help="write .github/workflows/markdown_linker.yml instead: rebuild "
        "backlinks on every push, for edits made in the Wiki.js editor",
    )
    install.add_argument(
        "--force", action="store_true", help="replace a file in the way"
    )
    args = parser.parse_args(argv)
    setup_logging(False)
    top = git_top(Path.cwd())
    try:
        if top is None:
            raise InstallError("not a git repository")
        if args.github_action:
            install_action(top, args.force)
        else:
            install_hook(top, args.force)
    except InstallError as exc:
        log.error("%s", exc)
        return 1
    return 0


def _late(module: str, name: str) -> Callable[[Sequence[str]], int]:
    """A command in ``module``, which imports this one: load it late."""

    def command(argv: Sequence[str]) -> int:
        return getattr(import_module(f"markdown_linker.{module}"), name)(argv)

    return command


# ``markdown_linker <command> ...``; page arguments are .md paths, so no clash.
COMMANDS = {
    "init": _init_cli,
    "hook": _hook_cli,
    "config": _config_cli,
    "snippet": _snippet_cli,
    "report": _report_cli,
    "move": _late("page_cli", "move_cli"),
    "delete": _late("page_cli", "delete_cli"),
    "mentions": _late("page_cli", "mentions_cli"),
    "export": _late("export", "cli"),
}
REMOVED_FLAGS = {
    "--config": "markdown_linker config set --in-db KEY=VALUE",
    "--del-config": "markdown_linker config unset --in-db KEY",
    "--wikijs-snippet": "markdown_linker snippet",
    "--MINDMAP_PAGE_LOC": "--mindmap-page-loc",
    "--ignore-type-check": "--no-type-check (off is now the default)",
    "--no-ignore-type-check": "--type-check",
}


def _removed_flag(argv: Sequence[str]) -> Optional[str]:
    for arg in argv:
        flag = arg.split("=", 1)[0]
        if flag in REMOVED_FLAGS:
            return f"{flag} was removed: use {REMOVED_FLAGS[flag]}"
    return None


def cli(argv: Optional[Sequence[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in COMMANDS:
        return COMMANDS[argv[0]](argv[1:])
    if argv and argv[0] == "run":
        argv = argv[1:]
    removed = _removed_flag(argv)
    if removed:
        setup_logging(False)
        log.error("%s", removed)
        return 2
    args = _parser().parse_args(argv)
    setup_logging(args.quiet)
    try:
        dotfile, db_path = locate(args.db, Path.cwd())
        settings = load_settings(
            {
                ROOT_KEY: args.root,
                TYPES_KEY: args.types,
                CHANGE_ONLY_KEY: args.change_only,
                TAG_CASE_KEY: args.tag_case,
                MINDMAP_KEY: args.mindmap_page_loc,
                DEFAULT_TYPE_KEY: args.default_type,
                TYPE_CHECK_KEY: args.type_check,
            },
            dotfile,
            db_path,
        )
        root = Path(settings[ROOT_KEY]).resolve()
        options = options_from(
            settings,
            markdown_list=(
                tuple(wiki_path(f, root, True) for f in args.files) or None
            ),
            validate_database=args.validate_database,
            deleted_list=tuple(wiki_path(f, root, False) for f in args.deleted),
            dry_run=args.dry_run,
        )
        report = DryRunReport() if args.dry_run else None
        ask = prompt_type if _interactive() else None
        run(str(root), db_path, options, report=report, ask=ask)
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
