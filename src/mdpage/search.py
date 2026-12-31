"""mdpage search: find pages under a folder.

Titles and tags come from the markdown_linker database (md_tracker, page_tag), so
they are as fresh as the last markdown_linker run. The body is read from the files,
and only when asked for (-b or -a). A page matches when every term (case-
insensitive) appears in at least one chosen field.

The database is opened read-only: searching never creates or changes it.
"""

from __future__ import annotations

import logging
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from markdown_linker.config.settings import DB_KEY, find_dotfile, load_dotfile
from markdown_linker.generated.mind_map import MARKER, MIND_MAP_ID, parse_page
from markdown_linker.markdown import Page
from markdown_linker.sql import connect_read_only
from markdown_linker.utils import format_rel_path, list_files
from markdown_linker.yaml import FrontMatterError, is_generated

FIELDS = ("title", "tags", "body")
DEFAULT_FIELDS = ("title", "tags")
DB_FIELDS = frozenset({"title", "tags"})

log = logging.getLogger(__name__)

_DB_QUERY = r"""
select mt.unique_id, mt.file_path, mt.title, pt.tag
from md_tracker mt left join page_tag pt on pt.page_id = mt.unique_id
where ? = '/' or mt.file_path = ? or mt.file_path like ? escape '\'
order by mt.file_path, pt.rowid
"""


class SearchError(ValueError):
    """The search can't run (no database)."""


@dataclass(frozen=True)
class Hit:
    path: str  # wiki path
    title: str


@dataclass
class _Entry:
    title: str = ""
    tags: list[str] = field(default_factory=list)
    body: str = ""
    page_id: str = ""


def find_db(start: Path, db_flag: Optional[str]) -> Path:
    """--db, else SQLITE_DB_PATH from the nearest .markdown_linker above ``start``
    or the current folder. The file must already exist."""
    db_path = Path(db_flag).resolve() if db_flag else None
    for place in () if db_path else (start.resolve(), Path.cwd()):
        found = find_dotfile(place)
        if found:
            db_path = Path(load_dotfile(found)[DB_KEY])
            break
    if db_path is None:
        raise SearchError(
            "no database: pass --db or create .markdown_linker with SQLITE_DB_PATH"
        )
    if not db_path.is_file():
        raise SearchError(
            f"database {db_path} not found: run markdown_linker first"
        )
    return db_path


def _like_prefix(prefix: str) -> str:
    """``prefix`` + '/%' with LIKE wildcards in the prefix escaped."""
    for char in ("\\", "%", "_"):
        prefix = prefix.replace(char, "\\" + char)
    return prefix + "/%"


def db_entries(db_path: Path, prefix: str) -> dict[str, _Entry]:
    """Title and tags of every tracked page at or under wiki path
    ``prefix``, keyed by wiki path. Opened read-only."""
    conn = connect_read_only(db_path)
    try:
        rows = conn.execute(
            _DB_QUERY, (prefix, prefix, _like_prefix(prefix))
        ).fetchall()
    finally:
        conn.close()
    entries: dict[str, _Entry] = {}
    for page_id, path, title, tag in rows:
        entry = entries.setdefault(
            path, _Entry(title=title or "", page_id=page_id)
        )
        if tag is not None:
            entry.tags.append(tag)
    return entries


def _is_mind_map(page: Page) -> bool:
    body = page.content["core"]
    return MARKER in body and parse_page(body) is not None


def file_entries(location: Path, root: Path) -> dict[str, _Entry]:
    """Title (from front matter) and body of every page file under
    ``location``. Hidden folders (.git) and generated pages (mind map, tag
    pages) are skipped; pages with bad front matter are skipped with a
    warning."""
    entries = {}
    for file in list_files(location.resolve(), root, is_markdown=True):
        try:
            page = Page.load(file, root)
        except FrontMatterError as exc:
            log.warning("skipping %s", exc)
            continue
        if not (_is_mind_map(page) or is_generated(page.front_matter)):
            title = page.front_matter.get("title")
            entries[page.rel_path] = _Entry(
                title="" if title is None else str(title),
                body=page.content["core"],
            )
    return entries


def _matches(texts: Collection[str], terms: Sequence[str]) -> bool:
    return all(any(term.lower() in text for text in texts) for term in terms)


def search(
    location: Path,
    root: Path,
    terms: Sequence[str],
    fields: Collection[str],
    db_path: Optional[Path],
) -> list[Hit]:
    """Pages under ``location`` matching ``terms`` in ``fields``, sorted by
    title. ``db_path`` is needed when fields include title or tags."""
    prefix = format_rel_path(location.resolve(), root)
    from_db = db_entries(db_path, prefix) if DB_FIELDS & set(fields) else {}
    from_files = file_entries(location, root) if "body" in fields else {}
    hits = []
    for path in set(from_db) | set(from_files):
        tracked, on_disk = from_db.get(path), from_files.get(path)
        if tracked and tracked.page_id == MIND_MAP_ID:
            continue
        texts = {
            "title": tracked.title.lower() if tracked else "",
            "tags": ", ".join(tracked.tags).lower() if tracked else "",
            "body": on_disk.body.lower() if on_disk else "",
        }
        if _matches([texts[f] for f in fields], terms):
            title = (tracked and tracked.title) or (on_disk and on_disk.title)
            hits.append(Hit(path, title or Path(path).stem))
    return sorted(hits, key=lambda hit: (hit.title.lower(), hit.path))
