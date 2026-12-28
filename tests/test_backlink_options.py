"""BACKLINK_CONTEXT, BACKLINK_GROUP_BY_TYPE and PROPAGATE_TITLES."""

from pathlib import Path

import pytest
from conftest import md_page

from markdown_linker.main import cli
from markdown_linker.markdown import Page
from markdown_linker.markdown.links import link_contexts
from markdown_linker.sql.schema import COLUMNS


def section(path: Path) -> str:
    text = path.read_text()
    return text[text.index("# Backlinks") :]


# ---------------------------------------------------------------------------
# context
# ---------------------------------------------------------------------------


def test_link_contexts_are_the_plain_line() -> None:
    text = (
        "- See [Beta](/b.md) for more, and [[g|Gee]].\n"
        "> quoted [[Beta]] line\n" + "x" * 200 + " [long](/l.md)\n"
    )
    contexts = link_contexts(text)
    assert contexts["/b.md"] == "See Beta for more, and Gee."
    assert contexts["[[Beta]]"] == "quoted Beta line"
    assert contexts["/l.md"].endswith("…") and len(contexts["/l.md"]) == 120


def test_linkage_has_a_context_column() -> None:
    assert "context" in COLUMNS["linkage"]


@pytest.fixture
def ctx(site) -> Path:
    root = site("BACKLINK_CONTEXT: true\n")
    (root / "a.md").write_text(
        md_page("a", "Alpha", "Intro.\n- See [Beta](/b.md) for more.\n")
    )
    (root / "b.md").write_text(md_page("b", "Beta"))
    return root


def test_context_line_round_trips(ctx: Path) -> None:
    assert cli(["-q"]) == 0
    expected = '# Backlinks\n\n- [Alpha](/a.md): "See Beta for more."\n'
    assert section(ctx / "b.md") == expected
    page = Page.load("/b.md", ctx)
    assert page.backlinks == {"/a.md": "Alpha"}  # the parser still reads it
    before = (ctx / "b.md").read_text()
    assert cli(["--validate-database", "-q"]) == 0
    assert (ctx / "b.md").read_text() == before


def test_context_follows_an_edit_of_the_linking_page(ctx: Path) -> None:
    assert cli(["-q"]) == 0
    (ctx / "a.md").write_text(md_page("a", "Alpha", "Now [Beta](/b.md).\n"))
    assert cli(["/a.md", "-q"]) == 0  # only a is given
    assert '- [Alpha](/a.md): "Now Beta."' in section(ctx / "b.md")


def test_turning_context_off_rewrites_the_section(ctx: Path, site) -> None:
    assert cli(["-q"]) == 0
    site()  # settings back to the defaults
    assert cli(["-q"]) == 0
    assert section(ctx / "b.md") == "# Backlinks\n\n- [Alpha](/a.md)\n"


# ---------------------------------------------------------------------------
# group by type
# ---------------------------------------------------------------------------


def test_group_by_type(site) -> None:
    root = site("BACKLINK_GROUP_BY_TYPE: true\n")
    link = "[B](/b.md)\n"
    (root / "a.md").write_text(md_page("a", "Alpha", link, "type: note\n"))
    (root / "c.md").write_text(md_page("c", "Cee", link, "type: quote\n"))
    (root / "n.md").write_text(md_page("n", "Nu", link, "type: note\n"))
    (root / "d.md").write_text(md_page("d", "Dee", link))
    (root / "b.md").write_text(md_page("b", "Beta"))
    assert cli(["-q"]) == 0
    assert section(root / "b.md") == (
        "# Backlinks\n\n"
        "## note\n\n- [Alpha](/a.md)\n- [Nu](/n.md)\n\n"
        "## quote\n\n- [Cee](/c.md)\n\n"
        "## untyped\n\n- [Dee](/d.md)\n"
    )
    assert set(Page.load("/b.md", root).backlinks) == {
        "/a.md",
        "/c.md",
        "/n.md",
        "/d.md",
    }
    before = (root / "b.md").read_text()
    assert cli(["--validate-database", "-q"]) == 0
    assert (root / "b.md").read_text() == before
    (root / "d.md").write_text(md_page("d", "Dee", link, "type: quote\n"))
    assert cli(["/d.md", "-q"]) == 0  # a type change moves it
    assert "## quote\n\n- [Cee](/c.md)\n- [Dee](/d.md)\n" in section(
        root / "b.md"
    )


def test_group_and_context_together(site) -> None:
    root = site("BACKLINK_GROUP_BY_TYPE: true\nBACKLINK_CONTEXT: true\n")
    (root / "a.md").write_text(
        md_page("a", "Alpha", "Go [B](/b.md).\n", "type: note\n")
    )
    (root / "b.md").write_text(md_page("b", "Beta"))
    assert cli(["-q"]) == 0
    assert section(root / "b.md") == (
        '# Backlinks\n\n## note\n\n- [Alpha](/a.md): "Go B."\n'
    )


# ---------------------------------------------------------------------------
# title propagation
# ---------------------------------------------------------------------------

LINKS = "[Beta](/b.md), [[Beta]], [the beta](/b.md), [[beta]].\n"


@pytest.fixture
def titled(site) -> Path:
    root = site()
    (root / "a.md").write_text(md_page("a", "Alpha", LINKS))
    (root / "b.md").write_text(md_page("b", "Beta"))
    (root / "l.md").write_text(
        md_page("l", "Locked", "[Beta](/b.md)\n").replace(
            "lock: false", "lock: true"
        )
    )
    (root / "o.md").write_text(md_page("o", "Other", "[other](/b.md)\n"))
    (root / "x.md").write_text(md_page("x", "Gone", "[Beta](/b.md)\n"))
    assert cli(["-q"]) == 0
    (root / "x.md").unlink()  # still in the database
    b = root / "b.md"
    b.write_text(b.read_text().replace("title: Beta", "title: Bee"))
    return root


def test_titles_are_not_propagated_by_default(titled: Path) -> None:
    assert cli(["/b.md", "-q"]) == 0
    assert LINKS in (titled / "a.md").read_text()


def test_propagate_titles(
    titled: Path, site, caplog: pytest.LogCaptureFixture
) -> None:
    site("PROPAGATE_TITLES: true\n")
    assert cli(["/b.md", "-q"]) == 0  # only the renamed page is given
    a = (titled / "a.md").read_text()
    assert "[Bee](/b.md), [[Bee]], [the beta](/b.md), [[Bee]]." in a
    assert "[Beta](/b.md)" in (titled / "l.md").read_text()  # locked
    assert "/l.md is locked" in caplog.text
    assert "- [Alpha](/a.md)" in section(titled / "b.md")  # still linked
    assert "[other](/b.md)" in (titled / "o.md").read_text()
