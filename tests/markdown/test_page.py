"""Tests for markdown_linker.markdown.Page."""

from pathlib import Path

import pytest

from markdown_linker.markdown import Page, link_finder
from markdown_linker.yaml import FrontMatterError

# Wiki.js writes empty values as "key: " (trailing space).
FRONT = """\
---
id: page-one-id
title: Page One
description:{space}
published: true
date: 2024-01-01T12:34:56.789Z
tags: a, b, c, a and b, d
editor: markdown
dateCreated: 2023-12-31T08:00:00.000Z
backlink: true
lock: false
---
""".format(
    space=" "
)

BODY = """\
# Page One

See [Ted](/not/ted.md) and [Universe](/universe.md "tooltip").
An image ![diagram](/img/d.png) and [web](https://example.com).
"""

# Exactly what the old tool wrote: blank line before and after the header.
OLD_BACKLINKS = """
# Backlinks

- [Beta](/b.md)
- [Alpha](/a.md)
"""


@pytest.fixture
def wiki(tmp_path: Path) -> Path:
    (tmp_path / "not").mkdir()
    return tmp_path


def write(wiki: Path, rel: str, text: str) -> Path:
    path = wiki / rel.lstrip("/")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# link_finder
# ---------------------------------------------------------------------------


def test_link_finder_maps_path_to_title() -> None:
    assert link_finder("[A](/a.md) and [B](/b.md)") == {
        "/a.md": "A",
        "/b.md": "B",
    }


def test_link_finder_drops_link_tooltip() -> None:
    assert link_finder('[A](/a.md "hover text")') == {"/a.md": "A"}


def test_link_finder_includes_images_and_urls() -> None:
    found = link_finder("![i](/i.png) [w](https://x.org)")
    assert found == {"/i.png": "i", "https://x.org": "w"}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("[W](/a_(b).md)", {"/a_(b).md": "W"}),
        ("[W](/a_(b).md 'tip')", {"/a_(b).md": "W"}),
        ("([W](/a.md))", {"/a.md": "W"}),
        ("[S](</my page.md>)", {"/my page.md": "S"}),
        ('[S](</my page.md> "tip")', {"/my page.md": "S"}),
    ],
)
def test_link_finder_handles_parentheses_and_angle_brackets(
    text: str, expected: dict
) -> None:
    assert link_finder(text) == expected


def test_link_finder_ignores_links_in_fenced_code() -> None:
    text = (
        "[real](/r.md)\n```md\n[fake](/f.md)\n```\n~~~\n[fake2](/f2.md)\n~~~\n"
    )
    assert link_finder(text) == {"/r.md": "real"}


def test_link_finder_ignores_links_in_unclosed_fence() -> None:
    assert link_finder("[real](/r.md)\n```\n[fake](/f.md)\n") == {
        "/r.md": "real"
    }


def test_link_finder_ignores_links_in_inline_code() -> None:
    text = "use `[fake](/f.md)` or ``[x](/y.md)`` but [real](/r.md)"
    assert link_finder(text) == {"/r.md": "real"}


# ---------------------------------------------------------------------------
# Page.load
# ---------------------------------------------------------------------------


def test_load_reads_paths_front_matter_and_id(wiki: Path) -> None:
    path = write(wiki, "/one.md", FRONT + BODY)
    page = Page.load(path, wiki)
    assert page.rel_path == "/one.md"
    assert page.path == str(path)
    assert page.front_matter["title"] == "Page One"
    assert page.unique_id == "page-one-id"
    assert page.need_update is False


def test_load_accepts_wiki_root_relative_path(wiki: Path) -> None:
    write(wiki, "/not/ted.md", FRONT + BODY)
    page = Page.load("/not/ted.md", wiki)
    assert page.rel_path == "/not/ted.md"
    assert page.path == str(wiki / "not" / "ted.md")


def test_load_finds_body_links_only(wiki: Path) -> None:
    page = Page.load(write(wiki, "/one.md", FRONT + BODY + OLD_BACKLINKS), wiki)
    assert page.links == {
        "/not/ted.md": "Ted",
        "/universe.md": "Universe",
        "/img/d.png": "diagram",
        "https://example.com": "web",
    }
    assert page.links_path == list(page.links)


def test_load_finds_backlinks_section(wiki: Path) -> None:
    page = Page.load(write(wiki, "/one.md", FRONT + BODY + OLD_BACKLINKS), wiki)
    assert page.backlinks == {"/b.md": "Beta", "/a.md": "Alpha"}
    assert page.backlinks_path == ["/b.md", "/a.md"]
    assert "# Backlinks" not in page.content["core"]


def test_load_flags_page_missing_required_keys(wiki: Path) -> None:
    page = Page.load(
        write(wiki, "/new.md", "---\ntitle: New\n---\nbody\n"), wiki
    )
    assert page.need_update is True
    assert len(page.unique_id) == 32


def test_load_raises_with_file_path_on_bad_front_matter(wiki: Path) -> None:
    path = write(wiki, "/bad.md", "---\ntags: a: b, c\n---\nbody\n")
    with pytest.raises(FrontMatterError, match="/bad.md"):
        Page.load(path, wiki)


def test_load_keeps_content_after_backlinks_section(wiki: Path) -> None:
    text = FRONT + BODY + OLD_BACKLINKS + "\n# Appendix\n\nKeep me.\n"
    page = Page.load(write(wiki, "/one.md", text), wiki)
    assert "Keep me." in page.content["core"]
    assert page.backlinks == {"/b.md": "Beta", "/a.md": "Alpha"}


def test_backlinks_header_inside_code_fence_is_not_a_section(
    wiki: Path,
) -> None:
    fenced = "```\n# Backlinks\n\n- [Fake](/f.md)\n```\n"
    path = write(wiki, "/one.md", FRONT + BODY + fenced)
    page = Page.load(path, wiki)
    assert page.backlinks == {}
    assert fenced in page.content["core"].replace("\r\n", "\n")
    page.save_to_disk()
    assert path.read_text(encoding="utf-8") == FRONT + BODY + fenced


def test_heading_inside_code_fence_does_not_end_backlinks_section(
    wiki: Path,
) -> None:
    text = FRONT + BODY + OLD_BACKLINKS + "```\n# not a heading\n```\n"
    page = Page.load(write(wiki, "/one.md", text), wiki)
    assert "# not a heading" not in page.content["core"]
    assert page.backlinks == {"/b.md": "Beta", "/a.md": "Alpha"}


def test_links_count(wiki: Path) -> None:
    page = Page.load(write(wiki, "/one.md", FRONT + BODY + OLD_BACKLINKS), wiki)
    assert page.links_count() == 4
    assert page.links_count(backlinks=True) == 2


# ---------------------------------------------------------------------------
# saving
# ---------------------------------------------------------------------------


def test_save_unchanged_page_without_backlinks_is_byte_identical(
    wiki: Path,
) -> None:
    path = write(wiki, "/one.md", FRONT + BODY)
    Page.load(path, wiki).save_to_disk()
    assert path.read_text(encoding="utf-8") == FRONT + BODY


def test_save_rewrites_old_backlinks_sorted_then_is_stable(wiki: Path) -> None:
    path = write(wiki, "/one.md", FRONT + BODY + OLD_BACKLINKS)
    Page.load(path, wiki).save_to_disk()
    first = path.read_text(encoding="utf-8")
    assert first == FRONT + BODY + (
        "\n# Backlinks\n\n- [Alpha](/a.md)\n- [Beta](/b.md)\n"
    )
    Page.load(path, wiki).save_to_disk()
    assert path.read_text(encoding="utf-8") == first


def test_link_add_backlink_creates_section(wiki: Path) -> None:
    path = write(wiki, "/one.md", FRONT + BODY)
    page = Page.load(path, wiki)
    page.link_add("not/ted.md", "Ted", backlink=True)
    assert page.need_update is True
    assert page.backlinks == {"/not/ted.md": "Ted"}
    page.save_to_disk()
    assert page.need_update is False
    assert path.read_text(encoding="utf-8").endswith(
        "\n\n# Backlinks\n\n- [Ted](/not/ted.md)\n"
    )


def test_link_add_regular_link_does_not_touch_backlinks(wiki: Path) -> None:
    page = Page.load(write(wiki, "/one.md", FRONT + BODY), wiki)
    page.link_add("/x.md", "X")
    assert page.links["/x.md"] == "X"
    assert page.backlinks == {}


def test_link_del_backlink_removes_it(wiki: Path) -> None:
    page = Page.load(write(wiki, "/one.md", FRONT + BODY + OLD_BACKLINKS), wiki)
    page.link_del("/a.md", backlink=True)
    assert page.backlinks == {"/b.md": "Beta"}
    assert page.need_update is True


def test_link_del_missing_key_changes_nothing(wiki: Path) -> None:
    page = Page.load(write(wiki, "/one.md", FRONT + BODY), wiki)
    page.link_del("/nope.md", backlink=True)
    assert page.need_update is False


def test_removing_last_backlink_drops_section(wiki: Path) -> None:
    path = write(wiki, "/one.md", FRONT + BODY + OLD_BACKLINKS)
    page = Page.load(path, wiki)
    page.link_del("/a.md", backlink=True)
    page.link_del("/b.md", backlink=True)
    page.save_to_disk()
    assert "# Backlinks" not in path.read_text(encoding="utf-8")


def test_save_adds_front_matter_to_page_without_it(wiki: Path) -> None:
    path = write(wiki, "/plain.md", BODY)
    page = Page.load(path, wiki)
    page.save_to_disk()
    text = path.read_text(encoding="utf-8")
    assert text.startswith(f"---\nid: {page.unique_id}\n")
    assert text.endswith(BODY)


def test_create_backlink_section_empty_when_no_backlinks(wiki: Path) -> None:
    page = Page.load(write(wiki, "/one.md", FRONT + BODY), wiki)
    assert page.create_backlink_section() == ""


def test_backlink_with_space_in_path_round_trips(wiki: Path) -> None:
    path = write(wiki, "/one.md", FRONT + BODY)
    page = Page.load(path, wiki)
    page.link_add("/my page.md", "Spaced", backlink=True)
    page.save_to_disk()
    assert "- [Spaced](</my page.md>)" in path.read_text(encoding="utf-8")
    assert Page.load(path, wiki).backlinks == {"/my page.md": "Spaced"}


def test_link_add_same_link_and_title_changes_nothing(wiki: Path) -> None:
    page = Page.load(write(wiki, "/one.md", FRONT + BODY + OLD_BACKLINKS), wiki)
    page.link_add("/a.md", "Alpha", backlink=True)
    assert page.need_update is False
    page.link_add("/a.md", "Alpha 2", backlink=True)
    assert page.need_update is True


def test_set_type_adds_type_and_keeps_other_lines(tmp_path: Path) -> None:
    path = tmp_path / "p.md"
    path.write_text(FRONT + BODY, encoding="utf-8")
    page = Page.load(path, tmp_path)
    page.set_type("note")
    assert page.page_type == "note" and page.need_update
    page.save_to_disk()
    text = path.read_text(encoding="utf-8")
    assert (
        text
        == FRONT.replace("lock: false\n", "lock: false\ntype: note\n") + BODY
    )


@pytest.mark.parametrize(
    "title, path, expected",
    [
        ("Alpha", "/a.md", "[Alpha](/a.md)"),
        ("Spaced", "/my notes/a b.md", "[Spaced](</my notes/a b.md>)"),
    ],
)
def test_format_link(title: str, path: str, expected: str) -> None:
    from markdown_linker.markdown import format_link

    assert format_link(title, path) == expected
