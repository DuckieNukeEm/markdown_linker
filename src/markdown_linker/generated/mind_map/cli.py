"""``markdown_linker mindmap``: everything mind map, in one subcommand.

* no mode flag: rewrite the mind map page now (``MINDMAP_PAGE_LOC``, or
  ``--page-loc``) from the database, only if it changed
* ``--snippet``: print the Wiki.js viewer
* ``-e/--export [FORMAT]``: the graph as html (default), json, dot or graphml

Every mode reads the database only (a copy in memory); a run still rewrites
the page on its own whenever MINDMAP_PAGE_LOC is set.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from markdown_linker.commands.logs import setup_logging
from markdown_linker.config.settings import (
    MINDMAP_KEY,
    ROOT_KEY,
    SettingsError,
    load_settings,
    locate,
)
from markdown_linker.generated.mind_map.export import (
    FORMATS,
    read_graph,
    render,
    require_database,
)
from markdown_linker.generated.mind_map.mind_map import (
    wikijs_snippet,
    write_mind_map,
)
from markdown_linker.sql import PageDB, SQLite

log = logging.getLogger("markdown_linker.main")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="markdown_linker mindmap",
        description="Write the mind map page now, print the Wiki.js viewer "
        "(--snippet), or export the graph (--export). Reads the database "
        "as it is: run markdown_linker first for fresh data.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--snippet",
        action="store_true",
        help="print the viewer for Wiki.js Head HTML (no database needed)",
    )
    mode.add_argument(
        "-e",
        "--export",
        nargs="?",
        const="html",
        choices=FORMATS,
        metavar="FORMAT",
        help="write the graph as html (default: a standalone viewer), "
        "json, dot or graphml",
    )
    parser.add_argument(
        "-o",
        "--output",
        metavar="FILE",
        help="with --export: write here (default stdout)",
    )
    parser.add_argument(
        "--page-loc",
        metavar="PATH",
        help="the page to write (.md, relative to ROOT_DIR); default "
        "MINDMAP_PAGE_LOC. Not stored",
    )
    parser.add_argument("--root", help="wiki root directory ('/' in links)")
    parser.add_argument("--db", help="path of the SQLite database")
    parser.add_argument(
        "--dry-run", action="store_true", help="say if the page would change"
    )
    parser.add_argument(
        "-q", "--quiet", action="store_true", help="only report problems"
    )
    return parser


def cli(argv: Sequence[str]) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.output and not args.export:
        parser.error("-o/--output needs --export")
    if args.snippet:
        print(wikijs_snippet(), end="")  # stdout is the product
        return 0
    setup_logging(args.quiet)
    try:
        dotfile, db_path = locate(args.db, Path.cwd())
        if args.export:
            _export(render(read_graph(db_path), args.export), args.output)
            return 0
        settings = load_settings(
            {ROOT_KEY: args.root, MINDMAP_KEY: args.page_loc}, dotfile, db_path
        )
        page = settings[MINDMAP_KEY]
        if not page:
            raise SettingsError(
                f"no mind map page: set {MINDMAP_KEY} or pass --page-loc"
            )
        require_database(db_path)
    except SettingsError as exc:
        log.error("%s", exc)
        return 1
    root = str(Path(settings[ROOT_KEY]).resolve())
    with SQLite(db_path, in_memory=True) as database:
        changed = write_mind_map(PageDB(database), root, page, args.dry_run)
    done = "would write" if args.dry_run else "wrote"
    print(f"{done if changed else 'unchanged'} {page}")
    return 0


def _export(text: str, output: str | None) -> None:
    if output is None:
        sys.stdout.write(text)
        return
    out = Path(output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
