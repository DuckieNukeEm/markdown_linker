"""``markdown_linker move OLD NEW``: move a page and rewrite every link to it.

Every page under the wiki root is scanned (not the database, which may be
stale). Links inside code are left alone; locked pages are never written.
Everything is checked before the first file changes.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from markdown_linker.markdown.code import mask_code
from markdown_linker.markdown.markdown import LINK_REGEX
from markdown_linker.utils import format_abs_path, format_rel_path, list_files
from markdown_linker.yaml import (
    FrontMatterError,
    is_true,
    parse_front_matter,
    yaml_splitter,
)

log = logging.getLogger(__name__)


class MoveError(ValueError):
    """The move can't happen; nothing was changed."""


@dataclass(frozen=True)
class Rewrite:
    path: str  # wiki path of the page to rewrite
    text: str  # its new text
    links: int  # how many links change


def wiki_path(arg: str, root: Path, must_exist: bool) -> str:
    """``arg`` as a wiki path: a file-system path under ``root`` if it (or,
    for a new path, its folder) exists there, else already a wiki path."""
    file = Path(arg).expanduser().resolve()
    there = file.exists() if must_exist else file.parent.exists()
    if file.is_relative_to(root) and there:
        return format_rel_path(file, root)
    return format_rel_path(arg.lstrip("/"), root)


def rewrite_links(text: str, old: str, new: str, root: Path) -> tuple[str, int]:
    """``text`` with every link to ``old`` pointing at ``new`` (anchors and
    queries kept; a target with spaces is wrapped in <>). Returns the text
    and how many links changed."""
    pieces, last, count = [], 0, 0
    for match in LINK_REGEX.finditer(mask_code(text)):  # same offsets
        group = 2 if match.group(2) else 3  # <angled> or bare target
        target = text[match.start(group) : match.end(group)]
        cut = min(
            (i for i in (target.find("#"), target.find("?")) if i >= 0),
            default=len(target),
        )
        if format_rel_path(target[:cut], root) != old:
            continue
        moved = new + target[cut:]
        if group == 3 and any(ch.isspace() for ch in moved):
            moved = f"<{moved}>"
        pieces += [text[last : match.start(group)], moved]
        last, count = match.end(group), count + 1
    return "".join(pieces) + text[last:], count


def _locked(text: str) -> bool:
    try:
        return is_true(parse_front_matter(yaml_splitter(text)[0]).get("lock"))
    except FrontMatterError:
        return True  # can't tell: treat as hands-off


def plan_move(
    root: Path, old: str, new: str
) -> tuple[list[Rewrite], list[str]]:
    """Check the move and work out every rewrite, without changing files.

    Returns the rewrites and the locked pages that also link to ``old``
    (not written, but the follow-up run must read them).
    """
    if not new.lower().endswith(".md"):
        raise MoveError(f"{new} must end in .md")
    if not Path(format_abs_path(old, root)).is_file():
        raise MoveError(f"{old} does not exist under {root}")
    if Path(format_abs_path(new, root)).exists():
        raise MoveError(f"{new} already exists")
    rewrites, locked = [], []
    for file in list_files(root, root, is_markdown=True):
        text = Path(file).read_text(encoding="utf-8")
        new_text, links = rewrite_links(text, old, new, root)
        if not links:
            continue
        path = format_rel_path(file, root)
        if _locked(text):
            log.warning(
                "%s is locked: its %d link(s) to %s were not changed",
                path,
                links,
                old,
            )
            locked.append(path)
            continue
        rewrites.append(Rewrite(path, new_text, links))
    return rewrites, locked


def apply_move(root: Path, old: str, new: str, rewrites: list[Rewrite]) -> None:
    """Write the rewritten pages, then move OLD to NEW."""
    for rewrite in rewrites:
        target = Path(format_abs_path(rewrite.path, root))
        target.write_text(rewrite.text, encoding="utf-8", newline="")
    destination = Path(format_abs_path(new, root))
    destination.parent.mkdir(parents=True, exist_ok=True)
    Path(format_abs_path(old, root)).rename(destination)
