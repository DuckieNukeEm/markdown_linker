"""Where settings come from: CLI flags > .backlinks > config table > defaults."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, Optional

import yaml

from backlinks.weave import DEFAULT_BACKLINK_FILE_TYPES
from backlinks.yaml import TAG_CASES

DOTFILE = ".backlinks"
DB_KEY = "SQLLIGHT_DB_PATH"
ROOT_KEY = "ROOT_DIR"
TYPES_KEY = "BACKLINK_FILE_TYPES"
CHANGE_ONLY_KEY = "CHANGE_ONLY"
TAG_CASE_KEY = "TAG_CASE"
RESERVED = frozenset({DB_KEY, "LAST_UPDATE", "LAST_RUN"})
DEFAULTS: dict[str, Any] = {
    TYPES_KEY: list(DEFAULT_BACKLINK_FILE_TYPES),
    CHANGE_ONLY_KEY: False,
    TAG_CASE_KEY: "keep",
}
_PATH_KEYS = (DB_KEY, ROOT_KEY)

HELP_TEXT = """\
HOW IT WORKS
  Each run reads pages, records their links in a SQLite DB, and writes a
  "# Backlinks" section into every page that is linked to.

WHERE SETTINGS COME FROM  (first match wins)
  1. command-line flags        --root, --db, --types, --tag-case ...
  2. .backlinks                YAML file, found by walking up from the cwd
  3. config table in the DB    set with --config / removed with --del-config
  4. built-in defaults

.backlinks  (YAML mapping; relative paths resolve against its folder)
  SQLLIGHT_DB_PATH: .git/backlinks.db    required
  ROOT_DIR: .                            optional (default: its folder)
  BACKLINK_FILE_TYPES: [.md, .html]      optional
  CHANGE_ONLY: false                     optional
  TAG_CASE: keep                         optional: keep, lower, upper, proper

TAG CASE
  Recases every tag, in the DB and in each page's front matter. A page is
  only rewritten when a run reads it (FILES, --change-only, the hook) or
  on --validate-database. Locked pages keep their tags; the DB is recased.

MIND MAP
  View mind_map: one row per edge, source_id -> target, where target_kind
  is 'page' (a link to that page id) or 'tag' (the tag is the node).

STORING SETTINGS IN THE DB
  backlinks --config KEY=VALUE [KEY=VALUE ...]   values parsed as YAML
  backlinks --del-config KEY [KEY ...]
  Neither runs a pass. SQLLIGHT_DB_PATH, LAST_UPDATE and LAST_RUN are reserved.

GIT PRE-COMMIT HOOK
  printf '#!/bin/sh\\nexec backlinks-hook\\n' > .git/hooks/pre-commit
  chmod +x .git/hooks/pre-commit
  On commit: processes staged pages (deletes and renames included), stages the
  pages it rewrote, and aborts if one of those has unstaged edits.
  Seed a new DB first: backlinks --validate-database
  Skip once: git commit --no-verify

EXIT CODES
  0 ok   1 settings error, or unstaged edits (hook)   2 duplicate page ids
"""


class SettingsError(ValueError):
    """A setting is missing, malformed or not allowed."""


def find_dotfile(start: Path) -> Optional[Path]:
    """The nearest .backlinks in ``start`` or any folder above it."""
    for folder in (start, *start.parents):
        candidate = folder / DOTFILE
        if candidate.is_file():
            return candidate
    return None


def load_dotfile(path: Path) -> dict[str, Any]:
    """Read a .backlinks mapping; relative paths resolve against its folder.

    ROOT_DIR defaults to that folder.
    """
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise SettingsError(f"{path}: invalid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise SettingsError(f"{path}: must be a YAML mapping of KEY: value")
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
    if reserved:
        raise SettingsError(
            f"reserved key(s) {reserved}: set {DB_KEY} in {DOTFILE}; "
            "LAST_UPDATE and LAST_RUN are written by backlinks"
        )


def resolve(
    cli: Mapping[str, Any],
    dotfile: Mapping[str, Any],
    db_config: Mapping[str, Any],
) -> dict[str, Any]:
    """Merge the sources (``None`` CLI values are unset) and check types."""
    given = {k: v for k, v in cli.items() if v is not None}
    merged = {**DEFAULTS, **db_config, **dotfile, **given}
    types = merged[TYPES_KEY]
    types = [types] if isinstance(types, str) else types
    merged[TYPES_KEY] = [str(t).lower() for t in types]
    if not isinstance(merged[CHANGE_ONLY_KEY], bool):
        raise SettingsError(f"{CHANGE_ONLY_KEY} must be true or false")
    merged[TAG_CASE_KEY] = str(merged[TAG_CASE_KEY]).strip().lower()
    if merged[TAG_CASE_KEY] not in TAG_CASES:
        raise SettingsError(
            f"{TAG_CASE_KEY} must be one of {', '.join(TAG_CASES)}"
        )
    return merged
