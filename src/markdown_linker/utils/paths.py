"""Path helpers.

Paths inside the wiki are stored "wiki-root relative": they start with '/' and
'/' means ROOT_DIR, e.g. '/not/ted.md' -> <ROOT_DIR>/not/ted.md. Absolute
filesystem paths are only built at the moment a file is read or written.
"""

from __future__ import annotations

import logging
import os
import posixpath
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Optional, Union

PathLike = Union[str, "os.PathLike[str]"]
log = logging.getLogger(__name__)

VALID = "Valid"
BROKEN = "Broken"
OTHER = "Other"

MARKDOWN_SUFFIXES = frozenset({".md"})
HTML_SUFFIXES = frozenset({".html", ".htm"})

# "scheme:" prefix (http:, https:, s3:, mailto:, ...). Two+ chars so a Windows
# drive letter like "C:" is not mistaken for a scheme.
_SCHEME_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]+):")


def format_rel_path(path: PathLike, root_dir: PathLike) -> str:
    """Return ``path`` as a wiki-root path ('/not/ted.md').

    Accepts an absolute filesystem path under ``root_dir``, a path that is
    already wiki-root relative, or a bare relative path.
    """
    root = Path(root_dir).resolve()
    candidate = Path(path)
    if candidate.is_absolute() and candidate.resolve().is_relative_to(root):
        relative = candidate.resolve().relative_to(root).as_posix()
    else:
        relative = str(path)
    return posixpath.normpath("/" + relative.lstrip("/"))


def format_abs_path(path: PathLike, root_dir: PathLike) -> str:
    """Return the absolute filesystem path for a wiki-root path."""
    return str(Path(root_dir).resolve() / str(path).lstrip("/"))


def check_if_exists(path: str, root_dir: PathLike) -> tuple[str, str]:
    """Classify a link target.

    Returns ``(scheme, path)`` for internet links, ``(VALID, path)`` or
    ``(BROKEN, path)`` for filesystem paths, and ``(OTHER, path)`` for
    anything else (empty, anchor-only). ``path`` is returned unchanged.
    """
    match = _SCHEME_RE.match(path)
    if match:
        return match.group(1).lower(), path
    file_part = path.split("#", 1)[0].split("?", 1)[0]
    if not file_part:
        return OTHER, path
    exists = Path(format_abs_path(file_part, root_dir)).is_file()
    return (VALID if exists else BROKEN), path


# Wiki.js locale prefix: /en/..., /pt-br/...
_LOCALE_RE = re.compile(r"^/[a-z]{2}(?:-[a-z]{2})?(?=/)", re.I)


@dataclass(frozen=True)
class LinkIndex:
    """Lookups for [[wikilinks]], all keys lowercase: ``names`` maps a file
    name (and a .md page's stem) to wiki paths, ``titles`` a page title."""

    names: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    titles: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


def is_skipped(rel_path: str, skip: Iterable[str]) -> bool:
    """Is ``rel_path`` one of ``skip`` (wiki paths) or inside one of them?"""
    return any(
        rel_path == s or rel_path.startswith(s.rstrip("/") + "/") for s in skip
    )


def build_index(
    root_dir: PathLike,
    titles: Mapping[str, Optional[str]] = {},
    skip: Iterable[str] = (),
) -> LinkIndex:
    """Index every file under ``root_dir`` but ``skip`` (generated pages,
    see is_skipped); ``titles`` is {wiki path: title}."""
    skip = tuple(skip)
    names: dict[str, list[str]] = defaultdict(list)
    for file in list_files(root_dir, root_dir):
        rel = format_rel_path(file, root_dir)
        if is_skipped(rel, skip):
            continue
        pure = PurePosixPath(rel)
        names[pure.name.lower()].append(rel)
        if pure.suffix.lower() in MARKDOWN_SUFFIXES:
            names[pure.stem.lower()].append(rel)
    by_title: dict[str, list[str]] = defaultdict(list)
    for path, title in titles.items():
        if title:
            by_title[str(title).strip().lower()].append(path)
    return LinkIndex(
        {k: tuple(v) for k, v in names.items()},
        {k: tuple(sorted(v)) for k, v in by_title.items()},
    )


def split_target(link: str) -> tuple[str, str]:
    """('/a.md', '#part') from '/a.md#part'; the rest starts at # or ?."""
    cut = min(
        (i for i in (link.find("#"), link.find("?")) if i >= 0),
        default=len(link),
    )
    return link[:cut], link[cut:]


def locale_prefix(file_part: str) -> str:
    """'/en' for '/en/notes/a', else ''."""
    match = _LOCALE_RE.match(file_part)
    return match.group(0) if match else ""


def _variants(path: str) -> list[str]:
    """``path``, then with .md added (Wiki.js links leave it off)."""
    return [path] if path.lower().endswith(".md") else [path, path + ".md"]


def find_page(
    file_part: str, page_path: str, root_dir: PathLike
) -> Optional[str]:
    """The wiki path of the file a link's file part names, or None.

    Tried in order: as written ('/a' from the root, 'a' from the linking
    page's folder), then from the root for a relative link (older wikis),
    each also with .md added and without a Wiki.js locale prefix.
    """
    if file_part.startswith("/"):
        bases = [posixpath.normpath(file_part)]
    else:
        folder = posixpath.dirname(page_path) or "/"
        bases = [
            posixpath.normpath(posixpath.join("/", folder, file_part)),
            posixpath.normpath("/" + file_part),
        ]
    root = Path(root_dir)
    for base in bases:
        prefix = locale_prefix(base)
        tries = _variants(base) + (
            _variants(base[len(prefix) :]) if prefix else []
        )
        for candidate in tries:
            if (root / candidate.lstrip("/")).is_file():
                return candidate
    return None


def _resolve_wikilink(raw: str, root_dir: PathLike, index: LinkIndex) -> str:
    inner = raw[2:-2]
    name, hashmark, anchor = inner.partition("#")
    name, rest = name.strip(), hashmark + anchor
    if "/" in name:
        found = find_page("/" + name.lstrip("/"), "/", root_dir)
        return found + rest if found else raw
    key = name.lower()
    hits = index.names.get(key) or index.titles.get(key) or ()
    if len(hits) > 1:
        log.warning("ambiguous wikilink %s: %s", raw, ", ".join(hits))
    return hits[0] + rest if len(hits) == 1 else raw


def resolve_link(
    raw: str,
    page_path: str,
    root_dir: PathLike,
    index: Optional[LinkIndex] = None,
) -> str:
    """The wiki path (plus any #anchor / ?query) that a link points at, or
    ``raw`` unchanged when it is a URL, an anchor, or points at nothing.

    ``raw`` is a link target as written in the page at ``page_path``, or a
    ``[[wikilink]]``. ``index`` (from build_index) is built when needed.
    """
    if raw.startswith("[[") and raw.endswith("]]"):
        return _resolve_wikilink(raw, root_dir, index or build_index(root_dir))
    if _SCHEME_RE.match(raw):
        return raw
    file_part, rest = split_target(raw)
    if not file_part:
        return raw
    found = find_page(file_part, page_path, root_dir)
    return found + rest if found else raw


def list_files(
    directory: PathLike,
    root_dir: PathLike,
    is_markdown: bool = False,
    is_html: bool = False,
) -> list[str]:
    """Return sorted absolute paths of files under ``directory``.

    ``directory`` may be absolute or wiki-root relative. Hidden directories
    (e.g. .git) are skipped. With no filter flags, every file is returned.
    """
    suffixes = wanted_suffixes(is_markdown, is_html)
    base = Path(directory)
    if not base.is_absolute() or not base.exists():
        base = Path(format_abs_path(directory, root_dir))
    return sorted(
        str(file)
        for file in base.rglob("*")
        if file.is_file()
        and not _is_hidden(file, base)
        and (suffixes is None or file.suffix.lower() in suffixes)
    )


def wants_html(types: Iterable[str]) -> bool:
    """True when backlink file ``types`` include an HTML suffix, so HTML
    pages must be read too."""
    return any(t.lower() in HTML_SUFFIXES for t in types)


def wanted_suffixes(is_markdown: bool, is_html: bool) -> frozenset[str] | None:
    """Suffixes to read; None means every file."""
    if not (is_markdown or is_html):
        return None
    return (MARKDOWN_SUFFIXES if is_markdown else frozenset()) | (
        HTML_SUFFIXES if is_html else frozenset()
    )


def _is_hidden(file: Path, base: Path) -> bool:
    return any(part.startswith(".") for part in file.relative_to(base).parts)


def wiki_path(arg: str, root: Path, must_exist: bool) -> str:
    """``arg`` as a wiki path: a file-system path under ``root`` if it (or,
    for a new path, its folder) exists there, else already a wiki path."""
    file = Path(arg).expanduser().resolve()
    there = file.exists() if must_exist else file.parent.exists()
    if file.is_relative_to(root) and there:
        return format_rel_path(file, root)
    return format_rel_path(arg.lstrip("/"), root)
