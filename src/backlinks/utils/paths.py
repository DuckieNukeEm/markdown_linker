"""Path helpers.

Paths inside the wiki are stored "wiki-root relative": they start with '/' and
'/' means ROOT_DIR, e.g. '/not/ted.md' -> <ROOT_DIR>/not/ted.md. Absolute
filesystem paths are only built at the moment a file is read or written.
"""

from __future__ import annotations

import os
import posixpath
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Union

PathLike = Union[str, "os.PathLike[str]"]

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
