"""The ``mdpage`` command: new, search and link.

Exit codes: 0 ok, 1 error (or no search match), 2 bad arguments.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Optional

from backlinks.settings import SettingsError
from mdpage.link import LinkError, find_root, link_for, page_link
from mdpage.new import NewPageError, new_page
from mdpage.search import FIELDS, search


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


def _search_parser(sub: argparse._SubParsersAction) -> None:
    find = sub.add_parser("search", help="find pages under a folder")
    find.add_argument("location", type=Path)
    find.add_argument("terms", nargs="+", metavar="TERM")
    find.add_argument("-a", "--all", action="store_true", help="all (default)")
    find.add_argument("-t", "--title", action="store_true", help="titles")
    find.add_argument("-g", "--tags", action="store_true", help="tags")
    find.add_argument("-b", "--body", action="store_true", help="page text")
    find.add_argument("--root", help="wiki root ('/' in links)")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mdpage", description="Make, find and link wiki pages."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    _new_parser(sub)
    _search_parser(sub)
    link = sub.add_parser("link", help="print a markdown link to a page")
    link.add_argument("md_file", type=Path)
    link.add_argument("--root", help="wiki root ('/' in links)")
    return parser


def _run_search(args: argparse.Namespace) -> int:
    chosen = [f for f in FIELDS if getattr(args, f)]
    fields = FIELDS if args.all or not chosen else chosen
    root = find_root(args.location, args.root) or args.location.resolve()
    pages = search(args.location, root, args.terms, fields)
    for page in pages:
        print(page_link(page))
    return 0 if pages else 1


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parser().parse_args(argv)
    logging.basicConfig(format="%(levelname)s %(name)s: %(message)s")
    try:
        if args.command == "new":
            print(
                new_page(
                    args.location,
                    args.title,
                    args.tags,
                    args.page_type,
                    args.citation,
                    args.lock,
                    args.backlink,
                    args.force,
                )
            )
            return 0
        if args.command == "search":
            return _run_search(args)
        print(link_for(args.md_file, find_root(args.md_file, args.root)))
        return 0
    except (NewPageError, LinkError, SettingsError) as exc:
        print(f"mdpage: error: {exc}", file=sys.stderr)
        return 1
