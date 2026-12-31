"""mdpage link: a ready-to-paste [Title](/wiki/path.md) for one page,
given as a file path or a wiki path.

'/' is the wiki root: --root, else ROOT_DIR from the nearest .markdown_linker.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from markdown_linker.config.settings import ROOT_KEY, find_dotfile, load_dotfile
from markdown_linker.markdown import Page, format_link
from markdown_linker.utils import format_abs_path


class LinkError(ValueError):
    """No link can be made for this file."""


def find_root(start: Path, root_flag: Optional[str]) -> Optional[Path]:
    """--root, else ROOT_DIR of the nearest .markdown_linker above ``start`` or
    the current folder; None if there is neither."""
    if root_flag:
        return Path(root_flag).resolve()
    for place in (start.resolve(), Path.cwd()):
        found = find_dotfile(place if place.is_dir() else place.parent)
        if found:
            return Path(load_dotfile(found)[ROOT_KEY]).resolve()
    return None


def page_link(page: Page) -> str:
    """The page's title (else its file name) linking to its wiki path."""
    title = page.front_matter.get("title")
    text = str(title) if title not in (None, "") else Path(page.rel_path).stem
    return format_link(text, page.rel_path)


def link_for(md_file: Path, root: Optional[Path]) -> str:
    if root is None:
        raise LinkError(
            "no wiki root: pass --root or add a .markdown_linker file"
        )
    path = md_file.resolve()
    if not path.is_file():  # not a file from here: try it as a wiki path
        path = Path(format_abs_path(md_file.as_posix(), root))
    if path.suffix.lower() != ".md":
        raise LinkError(f"{md_file} is not a .md file")
    if not path.is_file():
        raise LinkError(f"{md_file} does not exist")
    if not path.is_relative_to(root):
        raise LinkError(f"{md_file} is not under the wiki root {root}")
    return page_link(Page.load(path, root))
