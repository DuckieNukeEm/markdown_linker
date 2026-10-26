"""Read and write the YAML front matter at the top of a wiki page.

Uses PyYAML with the timestamp resolver removed, so Wiki.js dates such as
``2024-01-01T12:34:56.789Z`` stay strings and are written back byte for byte.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

import yaml

YAML_FIELDS: tuple[str, ...] = (
    "id",
    "title",
    "description",
    "published",
    "date",
    "tags",
    "editor",
    "dateCreated",
    "backlink",
    "lock",
)

_TIMESTAMP_TAG = "tag:yaml.org,2002:timestamp"
_FRONT_MATTER_RE = re.compile(r"\A---\r?\n(?:(.*?)\r?\n)?---(?:\r?\n|\Z)", re.S)


class FrontMatterError(ValueError):
    """The front matter could not be parsed into a mapping."""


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


def _required_defaults() -> dict[str, Any]:
    return {"id": uuid.uuid4().hex, "lock": False, "backlink": True}


def yaml_splitter(text: str) -> tuple[str, str]:
    """Split ``text`` into (front matter without '---' lines, rest)."""
    match = _FRONT_MATTER_RE.match(text)
    if not match:
        return "", text
    return match.group(1) or "", text[match.end() :]


def yaml_to_dict(yaml_portion: str) -> tuple[dict[str, Any], bool]:
    """Parse front matter, adding any missing required keys.

    Returns (data, changed) where ``changed`` is True if a required key
    (id, lock, backlink) had to be added. Raises FrontMatterError on bad YAML.
    """
    try:
        parsed = yaml.load(yaml_portion, Loader=_Loader) or {}
    except yaml.YAMLError as exc:
        raise FrontMatterError(str(exc)) from exc
    if not isinstance(parsed, dict):
        raise FrontMatterError("front matter is not a key/value mapping")
    missing = {
        key: value
        for key, value in _required_defaults().items()
        if parsed.get(key) in (None, "")
    }
    return {**parsed, **missing}, bool(missing)


def dict_to_yaml(data: dict[str, Any]) -> str:
    """Render ``data`` as a '---' delimited front matter block.

    Keys in YAML_FIELDS come first, in that order, then any other keys in
    their original order.
    """
    ordered = {key: data[key] for key in YAML_FIELDS if key in data}
    ordered.update({k: v for k, v in data.items() if k not in ordered})
    if not ordered:
        return "---\n---"
    body = yaml.dump(
        ordered,
        Dumper=_Dumper,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=float("inf"),
    )
    return f"---\n{body.rstrip(chr(10))}\n---"


def pull_yaml(text: str) -> tuple[str, str, dict[str, Any], bool]:
    """Return (body, front matter text, front matter dict, changed)."""
    yaml_portion, body = yaml_splitter(text)
    data, changed = yaml_to_dict(yaml_portion)
    return body, dict_to_yaml(data), data, changed
