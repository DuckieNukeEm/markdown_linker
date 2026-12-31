"""The ``mdpage`` command: new, search and link.

Exit codes: 0 ok, 1 error (or no search match), 2 bad arguments.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Optional

from markdown_linker.config.settings import SettingsError
from markdown_linker.markdown import format_link
from markdown_linker.sql import DatabaseError
from markdown_linker.yaml import FrontMatterError
from mdpage.link import LinkError, find_root, link_for
from mdpage.new import NewPageError, new_page, open_in_editor
from mdpage.search import (
    DB_FIELDS,
    DEFAULT_FIELDS,
    FIELDS,
    SearchError,
    find_db,
    search,
)


def _new_parser(sub: argparse._SubParsersAction) -> None:
    new = sub.add_parser("new", help="write a new page from a template")
    new.add_argument(
        "location", type=Path, help="a .md file, or a folder (needs --title)"
    )
    new.add_argument("--title", help="page title; also the # heading")
    new.add_argument("--tags", nargs="+", default=[], metavar="TAG")
    new.add_argument("--type", dest="page_type", metavar="TYPE")
    new.add_argument(
        "--citation", metavar="STYLE", help="quote pages only (default AMA)"
    )
    new.add_argument(
        "--lock", action=argparse.BooleanOptionalAction, default=False
    )
    new.add_argument(
        "--backlink", action=argparse.BooleanOptionalAction, default=True
    )
    new.add_argument("--force", action="store_true", help="replace a file")
    new.add_argument(
        "-N",
        "--no-open",
        action="store_true",
        help="don't open the new page in $VISUAL / $EDITOR",
    )


def _search_parser(sub: argparse._SubParsersAction) -> None:
    find = sub.add_parser("search", help="find pages under a folder")
    find.add_argument(
        "words",
        nargs="+",
        metavar="[LOCATION] TERM",
        help="LOCATION: a folder to search (default: the wiki root); the "
        "first word is LOCATION only if it is an existing folder and more "
        "words follow",
    )
    find.add_argument(
        "-a", "--all", action="store_true", help="title, tags and page text"
    )
    find.add_argument(
        "-t", "--title", action="store_true", help="titles (database)"
    )
    find.add_argument(
        "-g", "--tags", action="store_true", help="tags (database)"
    )
    find.add_argument(
        "-b", "--body", action="store_true", help="page text (reads the files)"
    )
    find.add_argument("--root", help="wiki root ('/' in links)")
    find.add_argument(
        "--db", help="markdown_linker database (default: .markdown_linker)"
    )
    output = find.add_mutually_exclusive_group()
    output.add_argument(
        "--json", action="store_true", help='print [{"title", "path"}, ...]'
    )
    output.add_argument(
        "--paths", action="store_true", help="print one wiki path per line"
    )
    find.epilog = "Default: titles and tags, from the database."


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mdpage", description="Make, find and link wiki pages."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    _new_parser(sub)
    _search_parser(sub)
    link = sub.add_parser("link", help="print a markdown link to a page")
    link.add_argument(
        "md_file", type=Path, help="the page: a file path or a wiki path"
    )
    link.add_argument("--root", help="wiki root ('/' in links)")
    return parser


def _location(words: Sequence[str], root_flag: Optional[str]):
    """(LOCATION folder, terms): the first word is LOCATION only if it is an
    existing folder and terms follow; else LOCATION is the wiki root."""
    if len(words) > 1 and Path(words[0]).is_dir():
        return Path(words[0]), list(words[1:])
    root = find_root(Path.cwd(), root_flag)
    if root is None:
        raise SearchError(
            "no LOCATION folder and no wiki root: pass a folder first, "
            "--root, or add a .markdown_linker"
        )
    return root, list(words)


def _run_search(args: argparse.Namespace) -> int:
    chosen = [f for f in FIELDS if getattr(args, f)]
    fields = FIELDS if args.all else chosen or DEFAULT_FIELDS
    location, terms = _location(args.words, args.root)
    root = find_root(location, args.root) or location.resolve()
    needs_db = bool(DB_FIELDS & set(fields))
    db_path = find_db(location, args.db) if needs_db else None
    hits = search(location, root, terms, fields, db_path)
    if args.json:
        print(json.dumps([{"title": h.title, "path": h.path} for h in hits]))
    for hit in [] if args.json else hits:
        print(hit.path if args.paths else format_link(hit.title, hit.path))
    return 0 if hits else 1


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parser().parse_args(argv)
    logging.basicConfig(format="%(levelname)s %(name)s: %(message)s")
    try:
        if args.command == "new":
            path = new_page(
                args.location,
                args.title,
                args.tags,
                args.page_type,
                args.citation,
                args.lock,
                args.backlink,
                args.force,
            )
            print(path, flush=True)  # before the editor takes the terminal
            warning = None if args.no_open else open_in_editor(path)
            if warning:
                print(f"mdpage: warning: {warning}", file=sys.stderr)
            return 0
        if args.command == "search":
            return _run_search(args)
        print(link_for(args.md_file, find_root(args.md_file, args.root)))
        return 0
    except (
        NewPageError,
        LinkError,
        SearchError,
        SettingsError,
        FrontMatterError,
        DatabaseError,
    ) as exc:
        print(f"mdpage: error: {exc}", file=sys.stderr)
        return 1
