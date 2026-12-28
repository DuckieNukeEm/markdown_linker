"""Read and write the YAML front matter at the top of a wiki page.

Uses PyYAML with the timestamp resolver removed, so Wiki.js dates such as
``2024-01-01T12:34:56.789Z`` stay strings and are written back byte for byte.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

import yaml

YAML_FIELDS: tuple[str, ...] = (
    "id",
    "title",
    "description",
    "published",
    "date",
    "tags",
    "type",
    "editor",
    "dateCreated",
    "backlink",
    "lock",
)

_TIMESTAMP_TAG = "tag:yaml.org,2002:timestamp"
_TOP_LEVEL_KEY = re.compile(r"^([^\s#:'\"-][^:]*):(?:\s|$)")
_FRONT_MATTER_RE = re.compile(
    r"\A---[ \t]*\r?\n(?:(.*?)\r?\n)?---[ \t]*(?:\r?\n|\Z)", re.S
)


TAG_CASES: tuple[str, ...] = ("keep", "lower", "upper", "proper")
DEFAULT_PAGE_TYPES: tuple[str, ...] = (
    "note",
    "quote",
    "book",
    "landing",
    "recipe",
    "idea",
    "plan",
    "connection",
    "howto",
    "chapter",
)
_TAG_WORD = re.compile(r"[^\s,]+")


class FrontMatterError(ValueError):
    """The front matter could not be parsed into a mapping."""


def is_true(value: Any) -> bool:
    """``True`` or the text "true" (any case); front matter flags."""
    return value is True or str(value).strip().lower() == "true"


def is_false(value: Any) -> bool:
    """``False`` or the text "false" (any case); front matter flags."""
    return value is False or str(value).strip().lower() == "false"


def _proper(word: str) -> str:
    return word[:1].upper() + word[1:].lower()


def apply_case(text: str, case: str) -> str:
    """Recase ``text``; proper case capitalises each space/comma-split word."""
    if case == "keep":
        return text
    if case == "lower":
        return text.lower()
    if case == "upper":
        return text.upper()
    if case == "proper":
        return _TAG_WORD.sub(lambda m: _proper(m.group()), text)
    raise ValueError(f"unknown tag case {case!r}; expected one of {TAG_CASES}")


def recase_tags(tags: Any, case: str) -> Any:
    """Recase a ``tags`` value, keeping its shape (string or list)."""
    if isinstance(tags, str):
        return apply_case(tags, case)
    if isinstance(tags, list):
        return [apply_case(t, case) if isinstance(t, str) else t for t in tags]
    return tags


def wikijs_time(now: datetime) -> str:
    """Wiki.js style UTC time, as in ``date:``: 2026-11-27T17:00:00.123Z."""
    utc = now.astimezone(timezone.utc)
    return f"{utc:%Y-%m-%dT%H:%M:%S}.{utc.microsecond // 1000:03d}Z"


def normalize_type(value: Any) -> Optional[str]:
    """A page ``type`` trimmed and lowercased; None when empty."""
    text = "" if value is None else str(value).strip().lower()
    return text or None


def split_tags(tags: Any) -> list[str]:
    """A ``tags`` value (comma string, list or scalar) as unique tag names."""
    if tags is None:
        return []
    items = tags if isinstance(tags, list) else str(tags).split(",")
    names = (str(t).strip() for t in items if t is not None)
    return list(dict.fromkeys(n for n in names if n))


def _without_timestamps(resolvers: dict) -> dict:
    return {
        first: [(tag, rx) for tag, rx in entries if tag != _TIMESTAMP_TAG]
        for first, entries in resolvers.items()
    }


class _Loader(yaml.SafeLoader):
    yaml_implicit_resolvers = _without_timestamps(
        yaml.SafeLoader.yaml_implicit_resolvers
    )


class _Dumper(yaml.SafeDumper):
    yaml_implicit_resolvers = _without_timestamps(
        yaml.SafeDumper.yaml_implicit_resolvers
    )


_Dumper.add_representer(
    type(None),
    lambda dumper, _: dumper.represent_scalar("tag:yaml.org,2002:null", ""),
)


# Pages markdown_linker writes itself (mind map, tag pages) have ids with
# this prefix; they are never read as wiki pages.
GENERATED_ID_PREFIX = "markdown_linker-"


def is_generated(front_matter: dict[str, Any]) -> bool:
    return str(front_matter.get("id", "")).startswith(GENERATED_ID_PREFIX)


def _required_defaults() -> dict[str, Any]:
    """Keys every page must have, in YAML_FIELDS order (id, backlink, lock)."""
    return {"id": uuid.uuid4().hex, "backlink": True, "lock": False}


def yaml_splitter(text: str) -> tuple[str, str]:
    """Split ``text`` into (front matter without '---' lines, rest)."""
    match = _FRONT_MATTER_RE.match(text)
    if not match:
        return "", text
    return match.group(1) or "", text[match.end() :]


def parse_front_matter(yaml_portion: str) -> dict[str, Any]:
    """Front matter as written: dates stay strings, no keys are added.

    Raises FrontMatterError on bad YAML or a non-mapping.
    """
    try:
        parsed = yaml.load(yaml_portion, Loader=_Loader) or {}
    except yaml.YAMLError as exc:
        raise FrontMatterError(str(exc)) from exc
    if not isinstance(parsed, dict):
        raise FrontMatterError("front matter is not a key/value mapping")
    return parsed


def yaml_to_dict(yaml_portion: str) -> tuple[dict[str, Any], bool]:
    """Parse front matter, adding any missing required keys.

    Returns (data, changed) where ``changed`` is True if a required key
    (id, lock, backlink) had to be added. Raises FrontMatterError on bad YAML.
    """
    parsed = parse_front_matter(yaml_portion)
    missing = {
        key: value
        for key, value in _required_defaults().items()
        if parsed.get(key) in (None, "")
    }
    return {**parsed, **missing}, bool(missing)


def _top_level_lines(original: str) -> dict[str, str]:
    """{key: line} for single-line ``key: value`` entries in ``original``."""
    lines = {}
    for line in original.splitlines():
        match = _TOP_LEVEL_KEY.match(line)
        if match:
            lines[match.group(1)] = line
    return lines


def _line_holds(line: str, key: str, value: Any) -> bool:
    """True if ``line`` on its own parses to exactly ``{key: value}``."""
    try:
        return yaml.load(line, Loader=_Loader) == {key: value}
    except yaml.YAMLError:
        return False


def _dump_entry(key: str, value: Any) -> str:
    if value is None:
        return f"{key}: "  # Wiki.js style for a new empty value
    return yaml.dump(
        {key: value},
        Dumper=_Dumper,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=float("inf"),
    ).rstrip("\n")


def dict_to_yaml(data: dict[str, Any], original: str = "") -> str:
    """Render ``data`` as a '---' delimited front matter block.

    Keys keep their order (added keys come last). A line from ``original``
    (the front matter as read) is reused byte for byte when its value is
    unchanged, so spacing and quoting stay as the author wrote them.
    """
    if not data:
        return "---\n---"
    kept = _top_level_lines(original)
    entries = [
        (
            kept[key]
            if key in kept and _line_holds(kept[key], key, value)
            else _dump_entry(key, value)
        )
        for key, value in data.items()
    ]
    return "---\n" + "\n".join(entries) + "\n---"


def pull_yaml(
    text: str, tag_case: str = "keep"
) -> tuple[str, str, dict[str, Any], bool]:
    """Return (body, front matter text, front matter dict, changed).

    Tags are recased per ``tag_case`` unless the page is locked.
    """
    yaml_portion, body = yaml_splitter(text)
    data, changed = yaml_to_dict(yaml_portion)
    if "tags" in data and not is_true(data.get("lock")):
        tags = recase_tags(data["tags"], tag_case)
        changed = changed or tags != data["tags"]
        data = {**data, "tags": tags}
    return body, dict_to_yaml(data, yaml_portion), data, changed
