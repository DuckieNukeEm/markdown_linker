"""mdpage new: write a new wiki page from a template.

Every page gets the same front matter; only the body depends on ``type``.
The body template is the first that exists of: ``TEMPLATES_DIR/<type>.md``,
the packaged ``templates/<type>.md``, ``TEMPLATES_DIR/default.md``, the
packaged ``templates/default.md``. Front matter is
rendered by markdown_linker's own ``dict_to_yaml``, so markdown_linker never has to
rewrite a page made here.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import uuid
from collections.abc import Sequence
from datetime import datetime, timezone
from importlib.resources import files
from pathlib import Path
from typing import Optional

from markdown_linker.config.settings import (
    DB_KEY,
    DEFAULT_TYPE_KEY,
    PAGE_TYPES_KEY,
    TEMPLATES_KEY,
    find_dotfile,
    load_dotfile,
    read_db_config,
    resolve,
)
from markdown_linker.yaml import dict_to_yaml, wikijs_time

BODY_TEMPLATES = ("quote", "recipe")  # other types use default.md
DEFAULT_CITATION = "AMA"
_CITATION_RE = re.compile(r"[A-Za-z]+")


class NewPageError(ValueError):
    """The page can't be written; nothing was changed."""


def slugify(text: str) -> str:
    """'Luck in Life' -> 'luck_in_life': lowercase, apostrophes dropped,
    every other run of non-letters/digits becomes one underscore."""
    text = re.sub(r"['’]", "", text.strip().lower())
    return re.sub(r"[\W_]+", "_", text).strip("_")


def _with_new_folders_slugged(folder: Path) -> Path:
    """``folder`` with spaces -> '_' in each part that doesn't exist yet."""
    built = Path(folder.anchor) if folder.is_absolute() else Path()
    for part in folder.parts[1:] if folder.is_absolute() else folder.parts:
        existing = built / part
        built = (
            existing if existing.exists() else built / part.replace(" ", "_")
        )
    return built


def target_path(location: Path, title: Optional[str]) -> Path:
    """The file to write: LOCATION itself if it ends in .md, else a file in
    the LOCATION folder named from the title."""
    if location.suffix.lower() == ".md":
        return _with_new_folders_slugged(location.parent) / location.name
    if not title or not slugify(title):
        raise NewPageError(
            f"{location} is a folder: pass --title to name the file"
        )
    return _with_new_folders_slugged(location) / f"{slugify(title)}.md"


def page_settings(start: Path) -> dict:
    """Settings as a run sees them (.markdown_linker, then the database's
    config table, then defaults), from the .markdown_linker nearest
    ``start``. SettingsError if they're bad."""
    found = find_dotfile(start.resolve())
    dotfile = load_dotfile(found) if found else {}
    db_config = read_db_config(dotfile[DB_KEY]) if found else {}
    return resolve({}, dotfile, db_config)


def templates_dir(settings: dict) -> Optional[Path]:
    """TEMPLATES_DIR as a folder that exists, or None when unset."""
    value = settings[TEMPLATES_KEY]
    if value is None:
        return None
    folder = Path(value).expanduser()
    if not folder.is_dir():
        raise NewPageError(f"{TEMPLATES_KEY} {folder} is not a folder")
    return folder


def check_options(
    page_type: Optional[str], citation: Optional[str], allowed: Sequence[str]
) -> tuple[Optional[str], str]:
    """Normalised (type, citation style); NewPageError if either is bad."""
    if page_type is not None:
        page_type = page_type.strip().lower() or None
    if page_type is not None and page_type not in allowed:
        raise NewPageError(
            f"unknown type {page_type!r}; allowed: {', '.join(allowed)}"
        )
    if citation is not None and page_type != "quote":
        raise NewPageError("--citation only applies to --type quote")
    citation = DEFAULT_CITATION if citation is None else citation
    if not _CITATION_RE.fullmatch(citation):
        raise NewPageError(
            f"--citation must be letters only (AMA, APA...), got {citation!r}"
        )
    return page_type, citation.upper()


def join_tags(values: Sequence[str]) -> Optional[str]:
    """['writing,', 'luck'] or ['writing, luck'] -> 'writing, luck'."""
    tags = [t.strip() for v in values for t in v.split(",") if t.strip()]
    return ", ".join(tags) or None


def _template(page_type: Optional[str], own: Optional[Path]) -> str:
    packaged = files("mdpage") / "templates"
    name = page_type or "default"
    candidates = [
        own and own / f"{name}.md",
        packaged / f"{name}.md" if name in BODY_TEMPLATES else None,
        own and own / "default.md",
    ]
    found = next((c for c in candidates if c and c.is_file()), None)
    return (found or packaged / "default.md").read_text(encoding="utf-8")


def body_for(
    page_type: Optional[str],
    title: Optional[str],
    citation: str,
    tags: Sequence[str] = (),
    now: Optional[datetime] = None,
    own_templates: Optional[Path] = None,
) -> str:
    """The template with its placeholders filled; unknown ``{x}`` stay."""
    values = {
        "{header}": f"# {title}" if title else "# Header",
        "{title}": title or "",
        "{tags}": join_tags(tags) or "",
        "{type}": page_type or "",
        "{date}": (now or datetime.now(timezone.utc)).date().isoformat(),
        "{citation}": citation,
    }
    text = _template(page_type, own_templates)
    for placeholder, value in values.items():
        text = text.replace(placeholder, value)
    return text


def render_page(
    title: Optional[str],
    tags: Sequence[str],
    page_type: Optional[str],
    lock: bool,
    backlink: bool,
    citation: str,
    now: datetime,
    page_id: str,
    own_templates: Optional[Path] = None,
) -> str:
    """The whole page. The front matter is the same for every type."""
    stamp = wikijs_time(now)
    front = {
        "title": title or None,
        "description": None,
        "published": True,
        "date": stamp,
        "tags": join_tags(tags),
        "editor": "markdown",
        "dateCreated": stamp,
        "id": page_id,
        "backlink": backlink,
        "lock": lock,
        "type": page_type,
    }
    body = body_for(page_type, title, citation, tags, now, own_templates)
    return f"{dict_to_yaml(front)}\n\n{body}"


def open_in_editor(path: Path) -> Optional[str]:
    """Open ``path`` in $VISUAL, else $EDITOR, else the desktop default
    (xdg-open), and wait. Returns a warning if it could not be opened."""
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR")
    command = shlex.split(editor) if editor else ["xdg-open"]
    try:
        subprocess.run([*command, str(path)], check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        return f"{path} was created but not opened ({exc}); set $EDITOR"
    return None


def new_page(
    location: Path,
    title: Optional[str],
    tags: Sequence[str],
    page_type: Optional[str],
    citation: Optional[str],
    lock: bool,
    backlink: bool,
    force: bool,
) -> Path:
    """Write the page and return its path. Checks everything first, so an
    error leaves the file system untouched. No ``page_type``: DEFAULT_TYPE."""
    settings = page_settings(location)
    if page_type is None:
        page_type = settings[DEFAULT_TYPE_KEY]
    page_type, citation = check_options(
        page_type, citation, settings[PAGE_TYPES_KEY]
    )
    own = templates_dir(settings)
    path = target_path(location, title)
    if path.exists() and not force:
        raise NewPageError(f"{path} already exists (use --force to replace it)")
    text = render_page(
        title,
        tags,
        page_type,
        lock,
        backlink,
        citation,
        datetime.now(timezone.utc),
        uuid.uuid4().hex,
        own,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path
