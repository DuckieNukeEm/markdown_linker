"""mdpage search: pages under a folder whose title, tags or body match.

A page matches when every term (case-insensitive) appears in at least one
of the chosen fields. The body excludes front matter and the # Backlinks
section, so a page doesn't match just because a matching page links to it.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path

from backlinks.markdown import Page
from backlinks.utils import list_files
from backlinks.yaml import FrontMatterError

FIELDS = ("title", "tags", "body")

log = logging.getLogger(__name__)


def page_text(page: Page) -> dict[str, str]:
    """Each searchable field of ``page``, lowercased."""
    title = page.front_matter.get("title")
    return {
        "title": ("" if title is None else str(title)).lower(),
        "tags": ", ".join(page.tags).lower(),
        "body": page.content["core"].lower(),
    }


def matches(page: Page, terms: Sequence[str], fields: Sequence[str]) -> bool:
    text = page_text(page)
    return all(
        any(term.lower() in text[field] for field in fields) for term in terms
    )


def _title_key(page: Page) -> str:
    title = page.front_matter.get("title")
    return (str(title) if title else Path(page.rel_path).stem).lower()


def search(
    location: Path, root: Path, terms: Sequence[str], fields: Sequence[str]
) -> list[Page]:
    """Matching pages under ``location``, sorted by title. Hidden folders
    (.git) are skipped; pages with bad front matter are skipped with a
    warning."""
    found = []
    for file in list_files(location.resolve(), root, is_markdown=True):
        try:
            page = Page.load(file, root)
        except FrontMatterError as exc:
            log.warning("skipping %s", exc)
            continue
        if matches(page, terms, fields):
            found.append(page)
    return sorted(found, key=_title_key)
