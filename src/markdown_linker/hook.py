"""Git pre-commit hook: run markdown_linker on the staged pages and stage what it
rewrote, so the backlinks land in the same commit."""

from __future__ import annotations

import argparse
import dataclasses
import logging
import subprocess
from collections.abc import Sequence
from pathlib import Path
from typing import Optional

from markdown_linker.book import DuplicateIdError
from markdown_linker.main import RunOptions, run, setup_logging
from markdown_linker.page_type import MissingTypeError
from markdown_linker.settings import (
    DEFAULT_TYPE_KEY,
    HELP_TEXT,
    IGNORE_TYPE_CHECK_KEY,
    MINDMAP_KEY,
    PAGE_TYPES_KEY,
    ROOT_KEY,
    TAG_CASE_KEY,
    TYPES_KEY,
    SettingsError,
    load_settings,
    locate,
)
from markdown_linker.utils import format_abs_path
from markdown_linker.utils.paths import wanted_suffixes, wants_html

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
    """Paths under ``root`` that markdown_linker reads, as absolute strings."""
    suffixes = wanted_suffixes(True, wants_html(types))
    return [
        str(p)
        for p in (path.resolve() for path in paths)
        if p.is_relative_to(root) and p.suffix.lower() in suffixes
    ]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="markdown_linker-hook",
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
    except MissingTypeError as exc:
        log.error("%s", exc)  # git shows it: the commit is blocked
        return 3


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
    options = RunOptions(
        markdown_list=tuple(pages),
        deleted_list=tuple(gone),
        backlink_file_types=tuple(types),
        tag_case=settings[TAG_CASE_KEY],
        page_types=tuple(settings[PAGE_TYPES_KEY]),
        mindmap_page_loc=settings[MINDMAP_KEY],
        default_type=settings[DEFAULT_TYPE_KEY],
        ignore_type_check=settings[IGNORE_TYPE_CHECK_KEY],
    )
    would = run(str(root), db_path, dataclasses.replace(options, dry_run=True))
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
    written = run(str(root), db_path, options)
    if written:
        _git(repo, "add", "--", *(format_abs_path(p, root) for p in written))
        log.info("updated and staged %d page(s)", len(written))
    return 0
