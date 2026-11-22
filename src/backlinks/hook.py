"""Git pre-commit hook: run backlinks on the staged pages and stage what it
rewrote, so the backlinks land in the same commit."""

from __future__ import annotations

import argparse
import logging
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Optional

from backlinks.book import DuplicateIdError
from backlinks.main import load_settings, locate, run, setup_logging
from backlinks.settings import (
    HELP_TEXT,
    PAGE_TYPES_KEY,
    ROOT_KEY,
    TAG_CASE_KEY,
    TYPES_KEY,
    SettingsError,
)
from backlinks.utils import format_abs_path
from backlinks.utils.paths import HTML_SUFFIXES, MARKDOWN_SUFFIXES

log = logging.getLogger(__name__)


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout


def _paths(output: str, repo: Path) -> set[Path]:
    return {(repo / p).resolve() for p in output.split("\0") if p}


def staged_changes(repo: Path) -> tuple[list[Path], list[Path]]:
    """(changed, deleted) staged paths. A rename is its old path deleted
    plus its new path changed; a copy is its new path changed."""
    tokens = iter(
        _git(repo, "diff", "--cached", "--name-status", "-M", "-z").split("\0")
    )
    changed, deleted = [], []
    for status in tokens:
        if not status:
            break
        kind = status[0]
        paths = [repo / next(tokens) for _ in range(2 if kind in "RC" else 1)]
        if kind in "RD":
            deleted.append(paths[0])
        if kind != "D":
            changed.append(paths[-1])
    return changed, deleted


def _pages(
    paths: Sequence[Path], root: Path, types: Sequence[str]
) -> list[str]:
    """Paths under ``root`` that backlinks reads, as absolute strings."""
    wants_html = any(t in HTML_SUFFIXES for t in types)
    suffixes = MARKDOWN_SUFFIXES | (
        HTML_SUFFIXES if wants_html else frozenset()
    )
    return [
        str(p)
        for p in (path.resolve() for path in paths)
        if p.is_relative_to(root) and p.suffix.lower() in suffixes
    ]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="backlinks-hook",
        description="Git pre-commit hook: update backlinks for staged pages.",
        epilog=HELP_TEXT,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "-q", "--quiet", action="store_true", help="only report problems"
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parser().parse_args(argv)
    setup_logging(args.quiet)
    try:
        return _hook()
    except (SettingsError, subprocess.CalledProcessError) as exc:
        log.error("%s", exc)
        return 1
    except DuplicateIdError as exc:
        log.error("%s", exc)
        return 2


def _hook() -> int:
    repo = Path(_git(Path.cwd(), "rev-parse", "--show-toplevel").strip())
    dotfile, db_path = locate(None, repo)
    settings = load_settings({}, dotfile, db_path)
    root = Path(settings[ROOT_KEY]).resolve()
    types = settings[TYPES_KEY]
    changed, deleted = staged_changes(repo)
    pages, gone = _pages(changed, root, types), _pages(deleted, root, types)
    if not pages and not gone:
        return 0
    options = dict(
        markdown_list=pages,
        deleted_list=gone,
        backlink_file_types=types,
        tag_case=settings[TAG_CASE_KEY],
        page_types=settings[PAGE_TYPES_KEY],
    )
    would = run(str(root), db_path, dry_run=True, **options)
    targets = {Path(format_abs_path(p, root)) for p in would}
    blocked = sorted(
        targets & _paths(_git(repo, "diff", "--name-only", "-z"), repo)
    )
    if blocked:
        log.error(
            "these pages would be rewritten but have unstaged edits; "
            "stage or stash them first: %s",
            ", ".join(str(p.relative_to(repo)) for p in blocked),
        )
        return 1
    written = run(str(root), db_path, **options)
    if written:
        _git(repo, "add", "--", *(format_abs_path(p, root) for p in written))
        log.info("updated and staged %d page(s)", len(written))
    return 0
