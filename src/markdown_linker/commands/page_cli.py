"""``markdown_linker move``, ``delete`` and ``mentions``: commands that edit
pages' text, then do a normal run over the pages they touched."""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence
from pathlib import Path

from markdown_linker.book import DuplicateIdError
from markdown_linker.commands.logs import setup_logging
from markdown_linker.config.settings import (
    ROOT_KEY,
    SettingsError,
    load_settings,
    locate,
)
from markdown_linker.markdown.edits.mentions import (
    DEFAULT_MIN_LENGTH,
    find_mentions,
    fix_mentions,
)
from markdown_linker.markdown.edits.move import (
    MoveError,
    _write,
    apply_delete,
    apply_move,
    plan_delete,
    plan_move,
)
from markdown_linker.pipeline.run import generated_paths, options_from, run
from markdown_linker.utils.paths import wiki_path

log = logging.getLogger("markdown_linker.main")


def _parser(name: str, description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=f"markdown_linker {name}", description=description
    )
    parser.add_argument("--root", help="wiki root directory ('/' in links)")
    parser.add_argument("--db", help="path of the SQLite database")
    parser.add_argument(
        "-q", "--quiet", action="store_true", help="only report problems"
    )
    return parser


def _dry_run_flag(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--dry-run", action="store_true", help="show what would change"
    )


def _setup(args: argparse.Namespace) -> tuple[dict, str, Path]:
    """Settings, DB path and wiki root; SettingsError if they're bad."""
    setup_logging(args.quiet)
    dotfile, db_path = locate(args.db, Path.cwd())
    settings = load_settings({ROOT_KEY: args.root}, dotfile, db_path)
    return settings, db_path, Path(settings[ROOT_KEY]).resolve()


def _run(
    settings: dict,
    db_path: str,
    root: Path,
    pages: Sequence[str],
    deleted: Sequence[str] = (),
) -> int:
    """A run over ``pages`` only; these commands never type pages. Exit
    code: 0, or 2 if two pages share an id (checked earlier; a safety net)."""
    try:
        run(
            str(root),
            db_path,
            options_from(
                settings,
                markdown_list=tuple(pages),
                deleted_list=tuple(deleted),
                default_type=None,
                type_check=False,
            ),
        )
    except DuplicateIdError as exc:
        log.error("%s", exc)
        return 2
    return 0


def _skip(settings: dict, root: Path) -> tuple[str, ...]:
    return generated_paths(options_from(settings), str(root))


def move_cli(argv: Sequence[str]) -> int:
    parser = _parser("move", "Move a page and rewrite every link to it.")
    parser.add_argument("old", help="the page to move (wiki or file path)")
    parser.add_argument("new", help="where to move it (.md)")
    _dry_run_flag(parser)
    args = parser.parse_args(argv)
    try:
        settings, db_path, root = _setup(args)
        old = wiki_path(args.old, root, must_exist=True)
        new = wiki_path(args.new, root, must_exist=False)
        rewrites, locked = plan_move(root, old, new, _skip(settings, root))
    except (SettingsError, MoveError) as exc:
        log.error("%s", exc)
        return 1
    except DuplicateIdError as exc:
        log.error("%s", exc)
        return 2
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
    return _run(settings, db_path, root, [new, *edited], [old])


def delete_cli(argv: Sequence[str]) -> int:
    parser = _parser(
        "delete",
        "Delete a page. Lists the links to it, which are left broken "
        "unless --unlink.",
    )
    parser.add_argument("page", help="the page to delete (wiki or file path)")
    parser.add_argument(
        "--unlink",
        action="store_true",
        help="turn each link to it into its text (locked pages: not)",
    )
    _dry_run_flag(parser)
    args = parser.parse_args(argv)
    try:
        settings, db_path, root = _setup(args)
        page = wiki_path(args.page, root, must_exist=True)
        plan = plan_delete(root, page, _skip(settings, root))
    except (SettingsError, MoveError) as exc:
        log.error("%s", exc)
        return 1
    except DuplicateIdError as exc:
        log.error("%s", exc)
        return 2
    linking = sorted(plan.rewrites + plan.locked, key=lambda r: r.path)
    if args.unlink:
        done = _counts(plan.rewrites)
        summary = (f"would unlink {done}", f"unlinked {done}")
    else:
        done = _counts(linking)
        summary = (f"{done} point at it", f"{done} are now broken")
    if args.dry_run:
        print(f"would delete {page}; {summary[0]}")
        for rewrite in linking:
            locked = " (locked)" if rewrite in plan.locked else ""
            print(f"  {rewrite.path}: {rewrite.links} link(s){locked}")
        return 0
    apply_delete(root, page, plan.rewrites if args.unlink else [])
    print(f"deleted {page}; {summary[1]}")
    return _run(settings, db_path, root, [r.path for r in linking], [page])


def _counts(rewrites: Sequence) -> str:
    links = sum(r.links for r in rewrites)
    return f"{links} link(s) in {len(rewrites)} page(s)"


def mentions_cli(argv: Sequence[str]) -> int:
    parser = _parser(
        "mentions",
        "List other pages' titles written in a page but not linked.",
    )
    parser.add_argument(
        "--fix",
        action="store_true",
        help="link the first mention of each title (locked pages: not)",
    )
    parser.add_argument(
        "--min-length",
        type=int,
        default=DEFAULT_MIN_LENGTH,
        metavar="N",
        help=f"ignore titles shorter than N characters "
        f"(default {DEFAULT_MIN_LENGTH})",
    )
    args = parser.parse_args(argv)
    try:
        settings, db_path, root = _setup(args)
        found = find_mentions(root, args.min_length, _skip(settings, root))
    except SettingsError as exc:
        log.error("%s", exc)
        return 1
    except DuplicateIdError as exc:
        log.error("%s", exc)
        return 2
    for m in found:
        print(f'{m.page}: "{m.title}" line {m.line}')
    if not args.fix:
        return 0
    rewrites = fix_mentions(root, found)
    _write(root, rewrites)
    print(f"linked {_counts(rewrites).replace('link(s)', 'mention(s)')}")
    if rewrites:
        return _run(settings, db_path, root, [r.path for r in rewrites])
    return 0
