"""The ``markdown_linker`` command: flags and settings in, a ``run`` (or a
subcommand from ``COMMANDS``) out. Exit codes: see docs/running.rst."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Optional

from markdown_linker.book import DuplicateIdError
from markdown_linker.commands.install import (
    InstallError,
    git_top,
    install_action,
    install_hook,
    write_dotfile,
)
from markdown_linker.commands.logs import setup_logging
from markdown_linker.commands.page_cli import delete_cli, mentions_cli, move_cli
from markdown_linker.commands.report import (
    CHECKS,
    ReportError,
    as_json,
    failing,
)
from markdown_linker.commands.report import render as render_health
from markdown_linker.commands.report import report as health_report
from markdown_linker.config.help_text import HELP_TEXT
from markdown_linker.config.settings import (
    CHANGE_ONLY_KEY,
    DB_KEY,
    DEFAULT_TYPE_KEY,
    DOTFILE,
    ROOT_KEY,
    TAG_CASE_KEY,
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
from markdown_linker.generated.mind_map.cli import cli as mindmap_cli
from markdown_linker.pipeline.dry_run import DryRunReport
from markdown_linker.pipeline.dry_run import render as render_report
from markdown_linker.pipeline.page_type import MissingTypeError, prompt_type
from markdown_linker.pipeline.run import options_from, run
from markdown_linker.sql import DatabaseError
from markdown_linker.utils.paths import wiki_path
from markdown_linker.yaml import TAG_CASES

# The log name stays "markdown_linker.main": it is part of the output.
log = logging.getLogger("markdown_linker.main")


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


def _interactive() -> bool:
    """Is someone at a terminal to answer the type prompt?"""
    return sys.stdin.isatty() and sys.stderr.isatty()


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


# ``markdown_linker <command> ...``; page arguments are .md paths, so no clash.
COMMANDS = {
    "init": _init_cli,
    "hook": _hook_cli,
    "config": _config_cli,
    "report": _report_cli,
    "move": move_cli,
    "delete": delete_cli,
    "mentions": mentions_cli,
    "mindmap": mindmap_cli,
}
_MAP_PAGE = (
    "markdown_linker mindmap --page-loc PATH (once), or "
    "config set MINDMAP_PAGE_LOC=PATH (every run)"
)
REMOVED_COMMANDS = {
    "snippet": "markdown_linker mindmap --snippet",
    "export": "markdown_linker mindmap --export [FORMAT]",
}
REMOVED_FLAGS = {
    "--config": "markdown_linker config set --in-db KEY=VALUE",
    "--del-config": "markdown_linker config unset --in-db KEY",
    "--wikijs-snippet": "markdown_linker mindmap --snippet",
    "--MINDMAP_PAGE_LOC": _MAP_PAGE,
    "--mindmap-page-loc": _MAP_PAGE,
    "--ignore-type-check": "--no-type-check (off is now the default)",
    "--no-ignore-type-check": "--type-check",
}


def _removed_flag(argv: Sequence[str]) -> Optional[str]:
    if argv and argv[0] in REMOVED_COMMANDS:
        return f"{argv[0]} was removed: use {REMOVED_COMMANDS[argv[0]]}"
    for arg in argv:
        flag = arg.split("=", 1)[0]
        if flag in REMOVED_FLAGS:
            return f"{flag} was removed: use {REMOVED_FLAGS[flag]}"
    return None


def cli(argv: Optional[Sequence[str]] = None) -> int:
    """``markdown_linker``: every subcommand, or a run. Exit codes: see
    docs/running.rst."""
    try:
        return _cli(list(sys.argv[1:] if argv is None else argv))
    except DatabaseError as exc:
        log.error("%s", exc)
        return 1


def _cli(argv: list[str]) -> int:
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
