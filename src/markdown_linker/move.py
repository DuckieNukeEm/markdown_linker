"""``markdown_linker move OLD NEW``: move a page and rewrite every link to it.

Every page under the wiki root is scanned (not the database, which may be
stale). Links inside code are left alone; locked pages are never written.
Everything is checked before the first file changes.
"""

from __future__ import annotations

import logging
import posixpath
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Optional

from markdown_linker.markdown.links import REFERENCE, WIKI, Link, find_links
from markdown_linker.utils import format_abs_path, format_rel_path, list_files
from markdown_linker.utils.paths import (
    LinkIndex,
    build_index,
    locale_prefix,
    resolve_link,
    split_target,
)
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


def _wiki_name(link: Link, new: str, old: str, index: LinkIndex) -> str:
    """A wikilink's new name: the new stem, or a path when the name was a
    path or the stem alone would be ambiguous."""
    written = link.raw[2:-2].split("#", 1)[0].strip()
    if "/" not in written and written.lower() not in index.names:
        return written  # matched a title, which a move doesn't change
    with_md = written.lower().endswith(".md")
    stem = PurePosixPath(new).name if with_md else PurePosixPath(new).stem
    others = set(index.names.get(stem.lower(), ())) - {old}
    if "/" in written or others:
        path = new.lstrip("/")
        return path if with_md else path[:-3]
    return stem


def _new_target(link: Link, new: str, page_path: str, root: Path) -> str:
    """``new`` written the way ``link`` was: absolute or relative, with or
    without .md and a Wiki.js locale prefix, anchor kept."""
    file_part, rest = split_target(link.raw)
    if file_part.startswith("/"):
        prefix = locale_prefix(file_part)
        real = any(  # "/en/..." is a real folder, not a Wiki.js locale
            (root / p.lstrip("/")).is_file()
            for p in (file_part, file_part + ".md")
        )
        moved = new if real or not prefix else prefix + new
    else:
        moved = posixpath.relpath(new, posixpath.dirname(page_path) or "/")
    if not file_part.lower().endswith(".md"):
        moved = moved[:-3]
    moved += rest
    if not link.angled and any(ch.isspace() for ch in moved):
        moved = f"<{moved}>"
    return moved


def rewrite_links(
    text: str,
    old: str,
    new: str,
    root: Path,
    page_path: str = "/",
    index: Optional[LinkIndex] = None,
) -> tuple[str, int]:
    """``text`` (the page at ``page_path``) with every link to ``old``
    pointing at ``new``, each kept in its written form; a reference link
    follows its rewritten definition. Returns the text and how many links
    (or definitions) changed."""
    index = index or build_index(root)
    pieces, last, count = [], 0, 0
    for link in find_links(text):
        if link.kind == REFERENCE:
            continue
        resolved = resolve_link(link.raw, page_path, root, index)
        if split_target(resolved)[0] != old:
            continue
        if link.kind == WIKI:
            moved = _wiki_name(link, new, old, index)
            if moved == text[link.start : link.end]:
                continue
        else:
            moved = _new_target(link, new, page_path, root)
        pieces += [text[last : link.start], moved]
        last, count = link.end, count + 1
    return "".join(pieces) + text[last:], count


def _front_matter(text: str) -> dict:
    return parse_front_matter(yaml_splitter(text)[0])


def _title(text: str) -> Optional[str]:
    try:
        return _front_matter(text).get("title")
    except FrontMatterError:
        return None


def _locked(text: str) -> bool:
    try:
        return is_true(_front_matter(text).get("lock"))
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
    texts = {
        format_rel_path(file, root): Path(file).read_text(encoding="utf-8")
        for file in list_files(root, root, is_markdown=True)
    }
    index = build_index(root, {p: _title(t) for p, t in texts.items()})
    rewrites, locked = [], []
    for path, text in texts.items():
        new_text, links = rewrite_links(text, old, new, root, path, index)
        if not links:
            continue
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
