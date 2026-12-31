"""A single wiki page: its front matter, body links and backlinks section."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from markdown_linker.markdown.code import mask_code
from markdown_linker.markdown.links import (
    escape_title,
    link_contexts,
    link_finder,
)
from markdown_linker.utils import format_abs_path, format_rel_path
from markdown_linker.utils.paths import LinkIndex, PathLike, resolve_link
from markdown_linker.yaml import (
    FrontMatterError,
    dict_to_yaml,
    is_false,
    is_true,
    normalize_type,
    pull_yaml,
    recase_tags,
    split_tags,
)

BACKLINKS_REGEX = re.compile(r"^# Backlinks[ \t]*(?:\r?\n|\Z)", re.M)
# The backlinks section runs until the next top-level heading or end of file.
NEXT_SECTION_REGEX = re.compile(r"^# ", re.M)
BACKLINKS_HEADER = "# Backlinks\n\n"
UNTYPED = "untyped"  # the group of pages with no type
# A section written with BACKLINK_CONTEXT or BACKLINK_GROUP_BY_TYPE.
DECORATED_REGEX = re.compile(r'^(?:## |- \[.*\]\(.*\): ")', re.M)


class PageReadError(FrontMatterError):
    """The page file can't be read as UTF-8 text."""


def backlinks_span(text: str) -> Optional[tuple[int, int]]:
    """(start, end) of the backlinks section: from its heading to the next
    top-level heading or the end. None if there is none."""
    searchable = mask_code(text, inline=False)
    header = BACKLINKS_REGEX.search(searchable)
    if not header:
        return None
    after = NEXT_SECTION_REGEX.search(searchable, header.end())
    return header.start(), after.start() if after else len(text)


def _empty_content() -> dict[str, str]:
    return {"yaml": "", "core": "", "backlinks": ""}


def _link_target(path: str) -> str:
    """Wrap ``path`` in <> when it would not survive as a bare link target."""
    return f"<{path}>" if any(ch.isspace() for ch in path) else path


def format_link(title: str, path: str) -> str:
    """``[title](path)``: ``[``, ``]`` and ``\\`` in ``title`` escaped,
    ``path`` wrapped in <> if it has spaces."""
    return f"[{escape_title(title)}]({_link_target(path)})"


@dataclass
class Page:
    """One markdown file. Build with ``Page.load``."""

    path: str
    root_dir: str
    rel_path: str = ""
    links: dict[str, str] = field(default_factory=dict)
    link_contexts: dict[str, str] = field(default_factory=dict)  # see links
    backlinks: dict[str, str] = field(default_factory=dict)
    # Set by sync.decorate: {backlink path: context line}, and {backlink
    # path: its page's type} to group the section by type (None: no groups).
    backlink_contexts: dict[str, str] = field(default_factory=dict)
    backlink_types: Optional[dict[str, Optional[str]]] = None
    need_update: bool = False
    content: dict[str, str] = field(default_factory=_empty_content)
    front_matter: dict[str, Any] = field(default_factory=dict)
    unique_id: str = ""
    tag_case: str = "keep"
    # As read from disk, for the run summary (what changed).
    start_backlinks: frozenset[str] = frozenset()
    start_type: Optional[str] = None

    @classmethod
    def load(
        cls, path: PathLike, root_dir: PathLike, tag_case: str = "keep"
    ) -> Page:
        """Read and parse the page at ``path`` (absolute or wiki-root).

        Tags are recased per ``tag_case`` (not in the file if it is locked).
        Raises FrontMatterError (with the page path) if its YAML is invalid,
        PageReadError (a FrontMatterError) if it isn't UTF-8.
        """
        page = cls(path=str(path), root_dir=str(root_dir), tag_case=tag_case)
        page.relative_maker()
        page.read_markdown()
        page.get_yaml()
        page.generate_unique_id()
        page.split_backlinks()
        page.populate_links()
        page.backlink_finder()
        page.start_backlinks = frozenset(page.backlinks)
        page.start_type = page.page_type
        return page

    @property
    def locked(self) -> bool:
        """``lock: true`` pages are read-only: the tool never writes them."""
        return is_true(self.front_matter.get("lock"))

    @property
    def accepts_backlinks(self) -> bool:
        """False when the page opts out with ``backlink: false``."""
        return not is_false(self.front_matter.get("backlink", True))

    @property
    def tags(self) -> list[str]:
        """Tag names in ``tag_case``, as stored in the database."""
        tags = self.front_matter.get("tags")
        return split_tags(recase_tags(tags, self.tag_case))

    @property
    def page_type(self) -> Optional[str]:
        """The front matter ``type``, trimmed and lowercased (None if unset)."""
        return normalize_type(self.front_matter.get("type"))

    def set_type(self, value: str) -> None:
        """Set ``type:`` and mark the page for saving."""
        self._set_front_matter("type", value)

    def set_date(self, value: str) -> None:
        """Set ``date:`` (Wiki.js: last saved) and mark the page for saving."""
        self._set_front_matter("date", value)

    def _set_front_matter(self, key: str, value: str) -> None:
        """Other front matter lines are kept byte for byte (``dict_to_yaml``
        reuses each unchanged line); ``key`` goes last if it is new."""
        self.front_matter = {**self.front_matter, key: value}
        self.content["yaml"] = dict_to_yaml(
            self.front_matter, self.content["yaml"]
        )
        self.need_update = True

    @property
    def links_path(self) -> list[str]:
        return list(self.links)

    @property
    def backlinks_path(self) -> list[str]:
        return list(self.backlinks)

    def relative_maker(self) -> None:
        self.rel_path = format_rel_path(self.path, self.root_dir)
        self.path = format_abs_path(self.rel_path, self.root_dir)

    def read_markdown(self) -> None:
        """Raises PageReadError if the file isn't UTF-8."""
        try:
            with open(self.path, encoding="utf-8", newline="") as handle:
                self.content["core"] = handle.read()
        except UnicodeDecodeError as exc:
            raise PageReadError(f"{self.rel_path}: {exc}") from exc

    def write_markdown(self, text: str) -> None:
        with open(self.path, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)

    def get_yaml(self) -> None:
        try:
            body, yaml_text, data, changed = pull_yaml(
                self.content["core"], self.tag_case
            )
        except FrontMatterError as exc:
            raise FrontMatterError(f"{self.rel_path}: {exc}") from exc
        self.content["core"] = body
        self.content["yaml"] = yaml_text
        self.front_matter = data
        self.need_update = self.need_update or changed

    def generate_unique_id(self) -> None:
        self.unique_id = str(self.front_matter["id"])

    def split_backlinks(self) -> tuple[str, str]:
        """Move the backlinks section out of the core text.

        Text after the section (a later top-level heading) stays in core.
        """
        text = self.content["core"]
        span = backlinks_span(text)
        if not span:
            return text, ""
        start, end = span
        self.content["core"] = text[:start] + text[end:]
        self.content["backlinks"] = text[start:end]
        return self.content["core"], self.content["backlinks"]

    def populate_links(self) -> None:
        self.links = link_finder(self.content["core"])
        self.link_contexts = link_contexts(self.content["core"])

    def resolve_links(self, index: Optional[LinkIndex] = None) -> None:
        """Key ``links`` (and ``link_contexts``) by the wiki path each link
        points at (relative, extension-less and [[wiki]] links included);
        see resolve_link."""
        resolved = {
            raw: resolve_link(raw, self.rel_path, self.root_dir, index)
            for raw in self.links
        }
        self.links = {resolved[raw]: title for raw, title in self.links.items()}
        contexts: dict[str, str] = {}
        for raw, context in self.link_contexts.items():
            contexts.setdefault(resolved.get(raw, raw), context)
        self.link_contexts = contexts

    def backlink_finder(self) -> None:
        self.backlinks = link_finder(self.content["backlinks"])

    def _link_dict(self, backlink: bool) -> dict[str, str]:
        return self.backlinks if backlink else self.links

    def link_add(self, path: str, header: str, backlink: bool = False) -> None:
        """Add (or retitle) a link; ``path`` is normalised to wiki-root form.

        Only marks the page for saving if something actually changed.
        """
        links = self._link_dict(backlink)
        key = format_rel_path(path, self.root_dir)
        if links.get(key) != header or key not in links:
            links[key] = header
            self.need_update = True

    def link_del(self, key: str, backlink: bool = False) -> None:
        """Remove a link if present; a missing key changes nothing."""
        links = self._link_dict(backlink)
        if key in links:
            del links[key]
            self.need_update = True

    def render_backlinks(self) -> str:
        """The backlinks section: lines sorted by title, each with its
        context if known, under ``## type`` headings if backlink_types."""
        if not self.backlinks:
            return ""
        groups: dict[Optional[str], list[str]] = {}
        for path, title in self.backlinks.items():
            line = f"- {format_link(title, path)}"
            if self.backlink_contexts.get(path):
                line += f': "{self.backlink_contexts[path]}"'
            types = self.backlink_types
            group = None if types is None else types.get(path) or UNTYPED
            groups.setdefault(group, []).append(line)
        if self.backlink_types is None:
            return BACKLINKS_HEADER + "\n".join(sorted(groups[None])) + "\n"
        order = sorted(groups, key=lambda name: (name == UNTYPED, name))
        return (
            BACKLINKS_HEADER
            + "\n\n".join(
                f"## {name}\n\n" + "\n".join(sorted(groups[name]))
                for name in order
            )
            + "\n"
        )

    @property
    def decorated(self) -> bool:
        """Does the section as read have context lines or type headings?"""
        return bool(DECORATED_REGEX.search(self.content["backlinks"]))

    def create_backlink_section(self) -> str:
        """Render the backlinks section into content['backlinks']."""
        self.content["backlinks"] = self.render_backlinks()
        return self.content["backlinks"]

    def save_to_disk(self) -> None:
        section = self.create_backlink_section()
        core = self.content["core"]
        if section:
            core = core.rstrip("\r\n") + "\n\n" + section
        self.write_markdown(self.content["yaml"] + "\n" + core)
        self.need_update = False

    def links_count(self, backlinks: bool = False) -> int:
        return len(self._link_dict(backlinks))
