"""Where settings come from: CLI flags > .markdown_linker > config table >
defaults.

``locate`` finds the .markdown_linker file and the DB, ``load_settings``
merges the sources for a run, and ``edit_config`` handles --config / --del-config.
"""

from __future__ import annotations

import json
import logging
import posixpath
import sqlite3
import textwrap
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, Optional

import yaml

from markdown_linker.sql import PageDB, SQLite, connect_read_only
from markdown_linker.weave import DEFAULT_BACKLINK_FILE_TYPES
from markdown_linker.yaml import DEFAULT_PAGE_TYPES, TAG_CASES

DOTFILE = ".markdown_linker"
OLD_DOTFILE = ".backlinks"  # name before the rename; now an error
DB_KEY = "SQLITE_DB_PATH"
OLD_DB_KEY = "SQLLIGHT_DB_PATH"  # misspelled name used before; now an error
ROOT_KEY = "ROOT_DIR"
TYPES_KEY = "BACKLINK_FILE_TYPES"
CHANGE_ONLY_KEY = "CHANGE_ONLY"
TAG_CASE_KEY = "TAG_CASE"
PAGE_TYPES_KEY = "PAGE_TYPES"
MINDMAP_KEY = "MINDMAP_PAGE_LOC"
DEFAULT_TYPE_KEY = "DEFAULT_TYPE"
IGNORE_TYPE_CHECK_KEY = "IGNORE_TYPE_CHECK"
RESERVED = frozenset({DB_KEY, OLD_DB_KEY, "LAST_UPDATE", "LAST_RUN"})
_RENAMED = f"{OLD_DB_KEY} was renamed: use {DB_KEY} in {DOTFILE}"
DEFAULTS: dict[str, Any] = {
    TYPES_KEY: list(DEFAULT_BACKLINK_FILE_TYPES),
    CHANGE_ONLY_KEY: False,
    TAG_CASE_KEY: "keep",
    PAGE_TYPES_KEY: list(DEFAULT_PAGE_TYPES),
    MINDMAP_KEY: None,
    DEFAULT_TYPE_KEY: None,
    IGNORE_TYPE_CHECK_KEY: False,
}
_PATH_KEYS = (DB_KEY, ROOT_KEY)

HELP_TEXT = """\
HOW IT WORKS
  Each run reads pages, records their links in a SQLite DB, and writes a
  "# Backlinks" section into every page that is linked to.

WHERE SETTINGS COME FROM  (first match wins)
  1. command-line flags        --root, --db, --types, --tag-case ...
  2. .markdown_linker          YAML file, found by walking up from the cwd
  3. config table in the DB    set with --config / removed with --del-config
  4. built-in defaults

.markdown_linker  (YAML mapping; relative paths resolve against its folder)
  SQLITE_DB_PATH: .git/backlinks.db      required
  ROOT_DIR: .                            optional (default: its folder)
  BACKLINK_FILE_TYPES: [.md, .html]      optional
  CHANGE_ONLY: false                     optional
  TAG_CASE: keep                         optional: keep, lower, upper, proper
  PAGE_TYPES: [note, quote, book, ...]   optional: allowed page types
  MINDMAP_PAGE_LOC: maps/mind-map.md     optional: no mind map page if unset
  DEFAULT_TYPE: note                     optional: type for untyped pages
  IGNORE_TYPE_CHECK: false               optional: true skips the type check

TAG CASE
  Recases every tag, in the DB and in each page's front matter. A page is
  only rewritten when a run reads it (FILES, --change-only, the hook) or
  on --validate-database. Locked pages keep their tags; the DB is recased.

PAGE TYPE
  "type:" in front matter (note, quote, ...) is stored in md_tracker.type,
  trimmed and lowercased. Values not in PAGE_TYPES are stored as NULL with
  a warning. Default PAGE_TYPES:
{DEFAULT_TYPES}
  A page this run reads with no type is given one, before anything is
  written (locked pages are skipped):
    --ignore-type-check / IGNORE_TYPE_CHECK   no check at all
    --default-type TYPE / DEFAULT_TYPE        every untyped page gets TYPE
    in a terminal                             you are asked, page by page
                                              (Enter skips, q quits)
    no terminal (hook, cron, piped)           the run stops, prints which
                                              pages and why, and exits 3
  --dry-run never asks; it lists the untyped pages.

MIND MAP
  View mind_map: one row per edge, source -> target. Columns: source_id,
  source_title, source_type, source_path, source_tags, target, target_title,
  target_type, target_path, target_tags, link_type. link_type is 'linked'
  (target is a tracked page id) or 'tag' (the tag is the node; the other
  target_* columns are NULL).
  With MINDMAP_PAGE_LOC set (a .md path relative to ROOT_DIR), every run
  rewrites that page, only if it changed, as a Wiki.js page holding the
  graph in one ```json block. The page is generated, so markdown_linker never
  reads it as a wiki page. Unset or deleted: the page stops being updated,
  but the file is not removed. To draw it, paste the output of
  markdown_linker --wikijs-snippet into Wiki.js Head HTML (see the README).

STORING SETTINGS IN THE DB
  markdown_linker --config KEY=VALUE [KEY=VALUE ...]  values parsed as YAML
  markdown_linker --del-config KEY [KEY ...]
  Neither runs a pass. SQLITE_DB_PATH, LAST_UPDATE and LAST_RUN are reserved.

OTHER COMMANDS
  markdown_linker report [--db DB]
      broken links, pages with no links, case-twin tags, untyped pages
  markdown_linker move OLD NEW [--dry-run]
      move a page and rewrite links to it

GIT PRE-COMMIT HOOK
  printf '#!/bin/sh\\nexec markdown_linker-hook\\n' > .git/hooks/pre-commit
  chmod +x .git/hooks/pre-commit
  On commit: processes staged pages (deletes and renames included), stages the
  pages it rewrote, and aborts if one of those has unstaged edits.
  Seed a new DB first: markdown_linker --validate-database
  Skip once: git commit --no-verify

EXIT CODES
  0 ok   1 settings error, or unstaged edits (hook)   2 duplicate page ids
  3 pages have no type and no terminal to ask (or you quit the prompt)
""".replace(
    "{DEFAULT_TYPES}",
    textwrap.fill(
        ", ".join(DEFAULT_PAGE_TYPES),
        76,
        initial_indent="    ",
        subsequent_indent="    ",
    ),
)


log = logging.getLogger(__name__)


class SettingsError(ValueError):
    """A setting is missing, malformed or not allowed."""


def find_dotfile(start: Path) -> Optional[Path]:
    """The nearest .markdown_linker in ``start`` or any folder above it.

    An old .backlinks found first is an error, so its settings are never
    silently ignored.
    """
    for folder in (start, *start.parents):
        candidate = folder / DOTFILE
        if candidate.is_file():
            return candidate
        if (folder / OLD_DOTFILE).is_file():
            raise SettingsError(
                f"{folder / OLD_DOTFILE}: rename it to {DOTFILE}"
            )
    return None


def load_dotfile(path: Path) -> dict[str, Any]:
    """Read a .markdown_linker mapping; relative paths resolve against its
    folder.

    ROOT_DIR defaults to that folder.
    """
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise SettingsError(f"{path}: invalid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise SettingsError(f"{path}: must be a YAML mapping of KEY: value")
    if OLD_DB_KEY in data:
        raise SettingsError(f"{path}: {_RENAMED}")
    if not data.get(DB_KEY):
        raise SettingsError(f"{path}: {DB_KEY} is required")
    data.setdefault(ROOT_KEY, ".")
    for key in _PATH_KEYS:
        if data.get(key):
            data[key] = str(path.parent / Path(str(data[key])).expanduser())
    return data


def parse_assignments(items: Iterable[str]) -> dict[str, Any]:
    """``["KEY=VALUE", ...]`` to a dict; values are parsed as YAML."""
    parsed = {}
    for item in items:
        key, sep, raw = item.partition("=")
        if not sep or not key.strip():
            raise SettingsError(f"expected KEY=VALUE, got {item!r}")
        try:
            value = yaml.safe_load(raw) if raw else ""
        except yaml.YAMLError:
            value = raw
        parsed[key.strip()] = value
    return parsed


def check_not_reserved(keys: Iterable[str]) -> None:
    reserved = sorted(set(keys) & RESERVED)
    if OLD_DB_KEY in reserved:
        raise SettingsError(_RENAMED)
    if reserved:
        raise SettingsError(
            f"reserved key(s) {reserved}: set {DB_KEY} in {DOTFILE}; "
            "LAST_UPDATE and LAST_RUN are written by markdown_linker"
        )


def _as_list(value: Any) -> list[str]:
    """A single value or a list, as a list of strings."""
    items = value if isinstance(value, (list, tuple)) else [value]
    return [str(item) for item in items]


def resolve(
    cli: Mapping[str, Any],
    dotfile: Mapping[str, Any],
    db_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Merge the sources (``None`` CLI values are unset) and check types."""
    given = {k: v for k, v in cli.items() if v is not None}
    merged = {**DEFAULTS, **db_config, **dotfile, **given}
    merged[TYPES_KEY] = [t.lower() for t in _as_list(merged[TYPES_KEY])]
    merged[PAGE_TYPES_KEY] = [
        t.strip().lower() for t in _as_list(merged[PAGE_TYPES_KEY])
    ]
    if not isinstance(merged[CHANGE_ONLY_KEY], bool):
        raise SettingsError(f"{CHANGE_ONLY_KEY} must be true or false")
    merged[TAG_CASE_KEY] = str(merged[TAG_CASE_KEY]).strip().lower()
    if merged[TAG_CASE_KEY] not in TAG_CASES:
        raise SettingsError(
            f"{TAG_CASE_KEY} must be one of {', '.join(TAG_CASES)}"
        )
    merged[MINDMAP_KEY] = _mind_map_page(merged[MINDMAP_KEY])
    _check_type_settings(merged)
    return merged


def _check_type_settings(merged: dict[str, Any]) -> None:
    """IGNORE_TYPE_CHECK is a bool; DEFAULT_TYPE is one of PAGE_TYPES."""
    if not isinstance(merged[IGNORE_TYPE_CHECK_KEY], bool):
        raise SettingsError(f"{IGNORE_TYPE_CHECK_KEY} must be true or false")
    value = merged[DEFAULT_TYPE_KEY]
    default = str(value).strip().lower() if value not in (None, "") else None
    if default is not None and default not in merged[PAGE_TYPES_KEY]:
        raise SettingsError(
            f"{DEFAULT_TYPE_KEY} must be one of "
            f"{', '.join(merged[PAGE_TYPES_KEY])}, got {value!r}"
        )
    merged[DEFAULT_TYPE_KEY] = default


def _mind_map_page(value: Any) -> Optional[str]:
    """MINDMAP_PAGE_LOC as a wiki path ('/maps/mind.md'); None or '' is off.

    Relative to ROOT_DIR; '..' cannot climb above it.
    """
    if value is None or value == "":
        return None
    path = posixpath.normpath("/" + str(value).strip().lstrip("/"))
    if not isinstance(value, str) or not path.endswith(".md"):
        raise SettingsError(
            f"{MINDMAP_KEY} must be a .md path relative to {ROOT_KEY}, "
            f"got {value!r}"
        )
    return path


def locate(db_flag: Optional[str], start: Path) -> tuple[dict, str]:
    """The nearest .markdown_linker (or {}) and the DB path: --db, then
    .markdown_linker."""
    found = find_dotfile(start)
    dotfile = load_dotfile(found) if found else {}
    db_path = db_flag or dotfile.get(DB_KEY)
    if not db_path:
        raise SettingsError(
            f"no database: pass --db or create {DOTFILE} with {DB_KEY}"
        )
    return dotfile, str(Path(db_path).expanduser().resolve())


def read_db_config(db_path: str) -> dict[str, Any]:
    """The config table, read-only; {} if the database doesn't exist yet."""
    if not Path(db_path).is_file():
        return {}
    conn = connect_read_only(db_path)
    try:
        rows = conn.execute("select key, value from config").fetchall()
    except sqlite3.OperationalError:  # a database without the config table
        return {}
    finally:
        conn.close()
    return {key: json.loads(value) for key, value in rows}


def load_settings(cli_values: dict, dotfile: dict, db_path: str) -> dict:
    """Resolved settings; ROOT_DIR is required."""
    settings = resolve(cli_values, dotfile, read_db_config(db_path))
    if not settings.get(ROOT_KEY):
        raise SettingsError(f"no wiki root: pass --root or set {ROOT_KEY}")
    return settings


def edit_config(
    db_path: str, sets: dict, deletes: Sequence[str], dotfile: dict
) -> None:
    """Apply --del-config, then --config, to the config table.

    The new values get the same checks a run applies (``resolve``), against
    the settings they will live with; a bad value stores nothing.
    """
    check_not_reserved([*sets, *deletes])
    with SQLite(db_path) as database:
        page_db = PageDB(database)
        kept = {
            k: v for k, v in page_db.load_config().items() if k not in deletes
        }
        resolve(sets, dotfile, kept)  # raises SettingsError: nothing stored
        removed = page_db.delete_config(deletes)
        page_db.save_config(sets)
        page_db.commit()
    for key in deletes:
        log.info("%s %s", "deleted" if key in removed else "not set:", key)
    for key, value in sets.items():
        log.info("stored %s = %r", key, value)
        if key in dotfile:
            log.warning(
                "%s is also set in %s, which takes precedence", key, DOTFILE
            )
