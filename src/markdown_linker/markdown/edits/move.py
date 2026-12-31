"""``markdown_linker move OLD NEW`` and ``delete PAGE``: rewrite every link
to a page, then move or delete it.

Every page under the wiki root is scanned (not the database, which may be
stale). Links inside code are left alone; locked pages are never written.
Everything is checked before the first file changes.
"""

from __future__ import annotations

import logging
import posixpath
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Optional

from markdown_linker.book import check_unique_ids
from markdown_linker.markdown.links import (
    DEFINITION,
    REFERENCE,
    WIKI,
    Link,
    find_links,
)
from markdown_linker.markdown.page import backlinks_span
from markdown_linker.utils import format_abs_path, format_rel_path, list_files
from markdown_linker.utils.paths import (
    LinkIndex,
    build_index,
    is_skipped,
    locale_prefix,
    resolve_link,
    split_target,
)
from markdown_linker.yaml import (
    FrontMatterError,
    is_generated,
    is_true,
    parse_front_matter,
    yaml_splitter,
)

# Old module name kept: it is part of the log output.
log = logging.getLogger("markdown_linker.move")


class MoveError(ValueError):
    """The move (or delete) can't happen; nothing was changed."""


# (start, end, replacement) for one link, or None to leave it alone.
Edit = Callable[[Link], Optional[tuple[int, int, str]]]


@dataclass(frozen=True)
class Rewrite:
    path: str  # wiki path of the page to rewrite
    text: str  # its new text
    links: int  # how many links change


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


def edit_links(
    text: str,
    target: str,
    root: Path,
    page_path: str,
    index: LinkIndex,
    edit: Edit,
) -> tuple[str, list[Link]]:
    """``text`` (the page at ``page_path``) with ``edit`` applied to every
    link that resolves to ``target``, and the links that changed. The
    backlinks section is left to the run that follows."""
    pieces, last, changed = [], 0, []
    section = backlinks_span(text) or (len(text), len(text))
    for link in find_links(text):
        if section[0] <= link.span[0] < section[1]:
            continue
        resolved = resolve_link(link.raw, page_path, root, index)
        change = split_target(resolved)[0] == target and edit(link)
        if not change or text[change[0] : change[1]] == change[2]:
            continue
        start, end, new = change
        pieces += [text[last:start], new]
        last = end
        changed.append(link)
    return "".join(pieces) + text[last:], changed


def move_edit(
    old: str, new: str, root: Path, page_path: str, index: LinkIndex
) -> Edit:
    """An Edit that points a link at ``new`` in its written form."""

    def move_one(link: Link) -> Optional[tuple[int, int, str]]:
        if link.kind == REFERENCE:
            return None  # its definition is rewritten
        if link.kind == WIKI:
            return link.start, link.end, _wiki_name(link, new, old, index)
        return link.start, link.end, _new_target(link, new, page_path, root)

    return move_one


def unlink_edit(text: str, page_path: str, index: LinkIndex) -> Edit:
    """An Edit that turns a link into the text it shows (an image's "!"
    goes too) and deletes a definition's line."""

    def unlink(link: Link) -> tuple[int, int, str]:
        start, end = link.span
        if link.kind == DEFINITION:
            newline = re.match(r"\r?\n", text[end : end + 2])
            return start, end + (len(newline.group()) if newline else 0), ""
        if text[start - 1 : start] == "!":
            start -= 1
        return start, end, text[link.text_span[0] : link.text_span[1]]

    return unlink


def read_page(file: Path) -> str:
    """The file's text as written: CRLF line ends are kept."""
    with open(file, encoding="utf-8", newline="") as handle:
        return handle.read()


def link_uses(links: Iterable[Link]) -> int:
    """How many of ``links`` are links (definitions are not)."""
    return sum(link.kind != DEFINITION for link in links)


def _front_matter(text: str) -> dict:
    return parse_front_matter(yaml_splitter(text)[0])


def _id(text: str) -> Optional[Any]:
    try:
        return _front_matter(text).get("id")
    except FrontMatterError:
        return None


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


def read_wiki(
    root: Path, skip: Iterable[str] = ()
) -> tuple[dict[str, str], LinkIndex]:
    """{wiki path: text} of every page under ``root`` (generated pages and
    ``skip`` left out) and the link index for them. Raises DuplicateIdError
    if two pages share an id, so callers stop before writing anything."""
    skip = tuple(skip)
    texts = {}
    for file in list_files(root, root, is_markdown=True):
        path = format_rel_path(file, root)
        try:
            text = read_page(Path(file))
        except UnicodeDecodeError as exc:
            log.warning("skipping page that isn't UTF-8: %s: %s", path, exc)
            continue
        if not is_skipped(path, skip) and not _generated(text):
            texts[path] = text
    check_unique_ids(
        (str(uid), path)
        for path, text in texts.items()
        if (uid := _id(text)) is not None
    )
    index = build_index(root, {p: _title(t) for p, t in texts.items()}, skip)
    return texts, index


def _generated(text: str) -> bool:
    try:
        return is_generated(_front_matter(text))
    except FrontMatterError:
        return False


@dataclass(frozen=True)
class EditPlan:
    rewrites: list[Rewrite]  # pages to write
    locked: list[Rewrite]  # pages that link too but are locked: not written


def plan_edits(
    root: Path,
    target: str,
    make_edit: Callable[[str, str, LinkIndex], Edit],
    skip: Iterable[str] = (),
    count: Callable[[list[Link]], int] = len,
) -> EditPlan:
    """Apply ``make_edit(text, page_path, index)`` to the links to ``target`` in
    every page, in memory. ``count`` says how many links a page changes."""
    texts, index = read_wiki(root, skip)
    rewrites, locked = [], []
    for path, text in texts.items():
        new_text, changed = edit_links(
            text, target, root, path, index, make_edit(text, path, index)
        )
        if not changed:
            continue
        rewrite = Rewrite(path, new_text, count(changed))
        if _locked(text):
            log.warning(
                "%s is locked: its %d link(s) to %s were not changed",
                path,
                rewrite.links,
                target,
            )
            locked.append(rewrite)
        else:
            rewrites.append(rewrite)
    return EditPlan(rewrites, locked)


def plan_move(
    root: Path, old: str, new: str, skip: Iterable[str] = ()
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

    def make_edit(text: str, path: str, index: LinkIndex) -> Edit:
        return move_edit(old, new, root, path, index)

    plan = plan_edits(root, old, make_edit, skip)
    return plan.rewrites, [r.path for r in plan.locked]


def _write(root: Path, rewrites: list[Rewrite]) -> None:
    for rewrite in rewrites:
        target = Path(format_abs_path(rewrite.path, root))
        target.write_text(rewrite.text, encoding="utf-8", newline="")


def apply_move(root: Path, old: str, new: str, rewrites: list[Rewrite]) -> None:
    """Write the rewritten pages, then move OLD to NEW."""
    _write(root, rewrites)
    destination = Path(format_abs_path(new, root))
    destination.parent.mkdir(parents=True, exist_ok=True)
    Path(format_abs_path(old, root)).rename(destination)


def plan_delete(root: Path, page: str, skip: Iterable[str] = ()) -> EditPlan:
    """Every link to ``page`` (counted as links, not definitions), with the
    pages as they would be with those links unlinked."""
    if not Path(format_abs_path(page, root)).is_file():
        raise MoveError(f"{page} does not exist under {root}")
    return plan_edits(root, page, unlink_edit, skip, count=link_uses)


def apply_delete(root: Path, page: str, rewrites: list[Rewrite]) -> None:
    """Write the rewritten pages, then delete ``page``."""
    _write(root, rewrites)
    Path(format_abs_path(page, root)).unlink()
