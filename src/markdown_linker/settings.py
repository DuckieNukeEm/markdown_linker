"""Where settings come from: CLI flags > .markdown_linker > config table >
defaults.

``locate`` finds the .markdown_linker file and the DB, ``load_settings``
merges the sources for a run, ``edit_dotfile`` and ``edit_config`` back
``config set`` / ``config unset``, and ``sources`` backs ``config show``.
"""

from __future__ import annotations

import difflib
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
EXTRA_PAGE_TYPES_KEY = "EXTRA_PAGE_TYPES"
TYPE_CHECK_KEY = "TYPE_CHECK"
TEMPLATES_KEY = "TEMPLATES_DIR"
PROPAGATE_KEY = "PROPAGATE_TITLES"
CONTEXT_KEY = "BACKLINK_CONTEXT"
GROUP_KEY = "BACKLINK_GROUP_BY_TYPE"
TAG_PAGES_KEY = "TAG_PAGES_DIR"
WRITTEN_KEYS = frozenset({"LAST_UPDATE", "LAST_RUN"})  # markdown_linker's own
RESERVED = frozenset({DB_KEY, OLD_DB_KEY, *WRITTEN_KEYS})
_RENAMED = f"{OLD_DB_KEY} was renamed: use {DB_KEY} in {DOTFILE}"
REPLACED = {
    OLD_DB_KEY: _RENAMED,
    "IGNORE_TYPE_CHECK": "IGNORE_TYPE_CHECK was replaced by TYPE_CHECK "
    "(default false; TYPE_CHECK: true asks for or requires a type)",
}
DEFAULTS: dict[str, Any] = {
    TYPES_KEY: list(DEFAULT_BACKLINK_FILE_TYPES),
    CHANGE_ONLY_KEY: False,
    TAG_CASE_KEY: "keep",
    PAGE_TYPES_KEY: list(DEFAULT_PAGE_TYPES),
    MINDMAP_KEY: None,
    DEFAULT_TYPE_KEY: None,
    EXTRA_PAGE_TYPES_KEY: [],
    TYPE_CHECK_KEY: False,
    TEMPLATES_KEY: None,
    PROPAGATE_KEY: False,
    CONTEXT_KEY: False,
    GROUP_KEY: False,
    TAG_PAGES_KEY: None,
}
_BOOL_KEYS = (CHANGE_ONLY_KEY, PROPAGATE_KEY, CONTEXT_KEY, GROUP_KEY)
_PATH_KEYS = (DB_KEY, ROOT_KEY, TEMPLATES_KEY)
KNOWN_KEYS = frozenset({*DEFAULTS, ROOT_KEY})  # settable in either place

HELP_TEXT = """\
HOW IT WORKS
  Each run reads pages, records their links in a SQLite DB, and writes a
  "# Backlinks" section into every page that is linked to.

COMMANDS
  markdown_linker init [--root DIR] [--db PATH] [--no-hook] [--no-run]
                       [--force]         write .markdown_linker, install the
                                         hook, run once over every page
  markdown_linker hook install [--github-action] [--force]
                                         the pre-commit hook (or a GitHub
                                         Action for Wiki.js editor changes)
  markdown_linker [run] [FILES] [flags]  one pass (flags above)
  markdown_linker config get KEY         the value a run would use
  markdown_linker config set KEY=VALUE ... [--in-db]
                                         write .markdown_linker (or the DB)
  markdown_linker config unset KEY ... [--in-db]
  markdown_linker config show            every setting and where it's from
  markdown_linker mindmap [--page-loc PATH] [--dry-run]
                                         write the mind map page now
  markdown_linker mindmap --snippet      mind map viewer for Wiki.js Head HTML
  markdown_linker mindmap -e [FORMAT] [-o FILE]
                                         the graph as html (default), json,
                                         dot or graphml
  markdown_linker report [--json] [--fail-on CHECK ...] [--refresh]
                                         broken links, unlinked pages,
                                         case-twin tags, untyped pages
  markdown_linker move OLD NEW [--dry-run]
                                         move a page, rewrite links to it
  markdown_linker delete PAGE [--unlink] [--dry-run]
                                         delete a page; list (or unlink)
                                         the links to it
  markdown_linker mentions [--fix] [--min-length N]
                                         titles written but not linked
  FILES, --deleted, OLD, NEW and PAGE take file paths or wiki paths
  (/notes/a.md).

WHERE SETTINGS COME FROM  (first match wins)
  1. command-line flags        --root, --db, --types, --tag-case ...
  2. .markdown_linker          YAML file, found by walking up from the cwd
  3. config table in the DB    config set --in-db / config unset --in-db
  4. built-in defaults
  An unknown key in 2 or 3 is an error.

.markdown_linker  (YAML mapping; relative paths resolve against its folder)
  SQLITE_DB_PATH: .git/backlinks.db      required
  ROOT_DIR: .                            optional (default: its folder)
  BACKLINK_FILE_TYPES: [.md, .html]      optional
  CHANGE_ONLY: false                     optional
  TAG_CASE: keep                         optional: keep, lower, upper, proper
  PAGE_TYPES: [note, quote, book, ...]   optional: allowed page types
  EXTRA_PAGE_TYPES: [essay]              optional: added to PAGE_TYPES
  MINDMAP_PAGE_LOC: maps/mind-map.md     optional: no mind map page if unset
  DEFAULT_TYPE: note                     optional: type for untyped pages
  TYPE_CHECK: false                      optional: true asks for a type
  TEMPLATES_DIR: templates               optional: mdpage new's own templates
  PROPAGATE_TITLES: false                optional: a new title renames link
                                         text that was the old title
  BACKLINK_CONTEXT: false                optional: each backlink shows the
                                         line its link is on
  BACKLINK_GROUP_BY_TYPE: false          optional: backlinks under ## type
  TAG_PAGES_DIR: tags                    optional: a generated page per tag

TAG CASE
  Recases every tag, in the DB and in each page's front matter. A page is
  only rewritten when a run reads it (FILES, --change-only, the hook) or
  on --validate-database. Locked pages keep their tags; the DB is recased.

PAGE TYPE
  "type:" in front matter (note, quote, ...) is stored in md_tracker.type,
  trimmed and lowercased. Values not in PAGE_TYPES are stored as NULL with
  a warning. Default PAGE_TYPES:
{DEFAULT_TYPES}
  A page this run reads with no type (locked pages are skipped):
    --default-type TYPE / DEFAULT_TYPE    gets TYPE
    else, --type-check / TYPE_CHECK: true
      in a terminal                       you are asked, page by page
                                          (Enter skips, q quits)
      no terminal (hook, cron, piped)     the run stops before writing,
                                          prints which pages, and exits 3
    else (the default)                    stays untyped
  --dry-run never asks; with the check on it lists the untyped pages.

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
  markdown_linker mindmap --snippet into Wiki.js Head HTML (see the
  README).

GIT PRE-COMMIT HOOK
  markdown_linker hook install     (or: markdown_linker init)
  On commit: processes staged pages (deletes and renames included), stages the
  pages it rewrote, and aborts if one of those has unstaged edits.
  Seed a new DB first: markdown_linker --validate-database
  Skip once: git commit --no-verify

EXIT CODES
  0 ok   1 settings error, or unstaged edits (hook)
  2 duplicate page ids, or a bad or removed flag
  3 pages have no type and no terminal to ask (or you quit the prompt)
  4 report --fail-on: a chosen check found something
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


def read_dotfile(path: Path) -> dict[str, Any]:
    """A .markdown_linker file as written (no paths resolved)."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise SettingsError(f"{path}: invalid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise SettingsError(f"{path}: must be a YAML mapping of KEY: value")
    return data


def load_dotfile(path: Path) -> dict[str, Any]:
    """Read a .markdown_linker mapping; relative paths resolve against its
    folder.

    ROOT_DIR defaults to that folder.
    """
    return _parse_dotfile(read_dotfile(path), path)


def _parse_dotfile(raw: Mapping[str, Any], path: Path) -> dict[str, Any]:
    if OLD_DB_KEY in raw:
        raise SettingsError(f"{path}: {_RENAMED}")
    if not raw.get(DB_KEY):
        raise SettingsError(f"{path}: {DB_KEY} is required")
    data = {ROOT_KEY: ".", **raw}
    for key in _PATH_KEYS:
        if data.get(key):
            data[key] = str(path.parent / Path(str(data[key])).expanduser())
    return data


def check_keys(
    keys: Iterable[str], where: str, allowed: Iterable[str], hint: str = ""
) -> None:
    """Every key is in ``allowed``; else name the closest valid key.

    ``hint`` is appended, with ``{key}`` filled in.
    """
    allowed = sorted(allowed)
    for key in keys:
        if key in allowed:
            continue
        if key in REPLACED:
            raise SettingsError(f"{where}: {REPLACED[key]}")
        close = difflib.get_close_matches(key, allowed, n=1)
        guess = f"; did you mean {close[0]}?" if close else "."
        raise SettingsError(
            f"{where}: unknown key {key!r}{guess} "
            f"Valid keys: {', '.join(allowed)}{hint.format(key=key)}"
        )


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
    """Merge the sources (``None`` CLI values are unset) and check keys and
    types. LAST_UPDATE / LAST_RUN in ``db_config`` are ignored."""
    check_keys(dotfile, DOTFILE, KNOWN_KEYS | {DB_KEY})
    db_config = {k: v for k, v in db_config.items() if k not in WRITTEN_KEYS}
    check_keys(
        db_config,
        "database config table",
        KNOWN_KEYS,
        hint="; remove it: markdown_linker config unset --in-db {key}",
    )
    given = {k: v for k, v in cli.items() if v is not None}
    merged = {**DEFAULTS, **db_config, **dotfile, **given}
    merged[TYPES_KEY] = [t.lower() for t in _as_list(merged[TYPES_KEY])]
    merged[EXTRA_PAGE_TYPES_KEY] = _names(merged, EXTRA_PAGE_TYPES_KEY)
    merged[PAGE_TYPES_KEY] = list(
        dict.fromkeys(
            _names(merged, PAGE_TYPES_KEY) + merged[EXTRA_PAGE_TYPES_KEY]
        )
    )
    for key in _BOOL_KEYS:
        if not isinstance(merged[key], bool):
            raise SettingsError(f"{key} must be true or false")
    merged[TAG_CASE_KEY] = str(merged[TAG_CASE_KEY]).strip().lower()
    if merged[TAG_CASE_KEY] not in TAG_CASES:
        raise SettingsError(
            f"{TAG_CASE_KEY} must be one of {', '.join(TAG_CASES)}"
        )
    merged[MINDMAP_KEY] = _mind_map_page(merged[MINDMAP_KEY])
    merged[TAG_PAGES_KEY] = _tag_pages_dir(merged[TAG_PAGES_KEY])
    if merged[TEMPLATES_KEY] is not None and not isinstance(
        merged[TEMPLATES_KEY], str
    ):
        raise SettingsError(f"{TEMPLATES_KEY} must be a folder path")
    _check_type_settings(merged)
    return merged


def _names(merged: Mapping[str, Any], key: str) -> list[str]:
    """A name or a list of names, trimmed and lowercased."""
    value = merged[key]
    if not isinstance(value, (list, tuple, str)):
        raise SettingsError(f"{key} must be a list of names, got {value!r}")
    return [t.strip().lower() for t in _as_list(value)]


def _check_type_settings(merged: dict[str, Any]) -> None:
    """TYPE_CHECK is a bool; DEFAULT_TYPE is one of PAGE_TYPES."""
    if not isinstance(merged[TYPE_CHECK_KEY], bool):
        raise SettingsError(f"{TYPE_CHECK_KEY} must be true or false")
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


def _tag_pages_dir(value: Any) -> Optional[str]:
    """TAG_PAGES_DIR as a wiki path ('/tags'); None or '' is off. A folder
    under ROOT_DIR, not ROOT_DIR itself."""
    if value is None or value == "":
        return None
    path = posixpath.normpath("/" + str(value).strip().strip("/"))
    if not isinstance(value, str) or path == "/":
        raise SettingsError(
            f"{TAG_PAGES_KEY} must be a folder under {ROOT_KEY}, "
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


def _known(config: Mapping[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in config.items() if k in KNOWN_KEYS}


def edit_config(
    db_path: str, sets: dict, deletes: Sequence[str], dotfile: dict
) -> None:
    """``config set/unset --in-db``: delete, then set, in the config table.

    The new values get the same checks a run applies (``resolve``), against
    the settings they will live with; a bad value stores nothing. A stored
    unknown key can be deleted, so a bad table can be fixed.
    """
    check_not_reserved([*sets, *deletes])
    check_keys(sets, "config set", KNOWN_KEYS)
    stored = read_db_config(db_path)
    check_keys(deletes, "config unset", KNOWN_KEYS | set(stored))
    kept = _known({k: v for k, v in stored.items() if k not in deletes})
    resolve(sets, _known(dotfile), kept)  # SettingsError: nothing stored
    with SQLite(db_path) as database:
        page_db = PageDB(database)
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


def edit_dotfile(start: Path, sets: dict, deletes: Sequence[str]) -> Path:
    """``config set/unset``: change the nearest .markdown_linker (or create
    one in ``start``). The result must load and pass a run's checks, else
    nothing is written. Comments in the file are lost (YAML round trip)."""
    found = find_dotfile(start)
    path = found or start / DOTFILE
    raw = read_dotfile(path) if found else {}
    allowed = KNOWN_KEYS | {DB_KEY}
    check_keys(sets, "config set", allowed)
    check_keys(deletes, "config unset", allowed | set(raw))
    new = {k: v for k, v in raw.items() if k not in deletes}
    new.update(sets)
    parsed = _parse_dotfile(new, path)
    resolve({}, parsed, _known(read_db_config(parsed[DB_KEY])))
    text = path.read_text(encoding="utf-8") if found else ""
    if any(line.lstrip().startswith("#") for line in text.splitlines()):
        log.warning("%s: comments were not kept", path)
    path.write_text(yaml.safe_dump(new, sort_keys=False), encoding="utf-8")
    for key in deletes:
        log.info("%s %s", "deleted" if key in raw else "not set:", key)
    for key, value in sets.items():
        log.info("stored %s = %r in %s", key, value, path)
    return path


def sources(
    cli: Mapping[str, Any],
    dotfile: Mapping[str, Any],
    db_config: Mapping[str, Any],
) -> dict[str, str]:
    """{key: where its value comes from} for every setting a run uses."""
    named = (
        ("flag", {k for k, v in cli.items() if v is not None}),
        (DOTFILE, set(dotfile)),
        ("database", set(db_config)),
    )
    return {
        key: next((name for name, keys in named if key in keys), "default")
        for key in (DB_KEY, ROOT_KEY, *DEFAULTS)
    }
