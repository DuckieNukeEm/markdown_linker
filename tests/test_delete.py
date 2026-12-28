"""``markdown_linker delete PAGE [--unlink] [--dry-run]``."""

from pathlib import Path

import pytest
from conftest import md_page

from markdown_linker.main import cli
from markdown_linker.sql import PageDB, SQLite

A_BODY = (
    "See [Beta](/b.md) and ![pic](/b.md).\n"
    "Wiki [[b]] and [[b|Bee]].\n"
    "Ref [the b][r] here.\n\n"
    "[r]: /b.md\n"
    "```\n[code](/b.md)\n```\n"
)


@pytest.fixture
def linked(site) -> Path:
    """/a.md links to /b.md five ways; locked /d.md links to it; /b.md
    links to /c.md. One run has made the backlinks."""
    root = site()
    (root / "a.md").write_text(md_page("a", "Alpha", A_BODY))
    (root / "b.md").write_text(md_page("b", "Beta", "To [Gamma](/c.md).\n"))
    (root / "c.md").write_text(md_page("c", "Gamma"))
    (root / "d.md").write_text(
        md_page("d", "Delta", "[Beta](/b.md)\n").replace(
            "lock: false", "lock: true"
        )
    )
    assert cli(["-q"]) == 0
    assert "- [Beta](/b.md)" in (root / "c.md").read_text()
    return root


def tracked(root: Path) -> set:
    with SQLite(root.parent / "wiki.db") as database:
        return {row["file_path"] for row in PageDB(database).pull_md()}


def tree(root: Path) -> dict:
    return {p: p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_dry_run_lists_inbound_links_and_changes_nothing(
    linked: Path, capsys: pytest.CaptureFixture
) -> None:
    before = tree(linked)
    assert cli(["delete", "/b.md", "--dry-run", "-q"]) == 0
    assert tree(linked) == before
    out = capsys.readouterr().out
    assert "would delete /b.md; 6 link(s) in 2 page(s) point at it" in out
    assert "  /a.md: 5 link(s)\n" in out
    assert "  /d.md: 1 link(s) (locked)\n" in out


def test_delete_leaves_links_and_cleans_backlinks(
    linked: Path, capsys: pytest.CaptureFixture
) -> None:
    assert cli(["delete", "b.md", "-q"]) == 0  # a file path works too
    assert not (linked / "b.md").exists()
    assert "[Beta](/b.md)" in (linked / "a.md").read_text()
    assert "# Backlinks" not in (linked / "c.md").read_text()
    assert "/b.md" not in tracked(linked)
    out = capsys.readouterr().out
    assert "deleted /b.md; 6 link(s) in 2 page(s) are now broken" in out


def test_unlink_keeps_link_text(
    linked: Path, caplog: pytest.LogCaptureFixture
) -> None:
    assert cli(["delete", "/b.md", "--unlink", "-q"]) == 0
    a = (linked / "a.md").read_text()
    assert "See Beta and pic.\nWiki b and Bee.\nRef the b here." in a
    assert "[r]:" not in a
    assert "```\n[code](/b.md)\n```" in a  # code is left alone
    assert "[Beta](/b.md)" in (linked / "d.md").read_text()  # locked
    assert "/d.md is locked" in caplog.text
    assert "# Backlinks" not in (linked / "c.md").read_text()


def test_unlink_dry_run_says_what_it_would_unlink(
    linked: Path, capsys: pytest.CaptureFixture
) -> None:
    before = tree(linked)
    assert cli(["delete", "/b.md", "--unlink", "--dry-run", "-q"]) == 0
    assert tree(linked) == before
    out = capsys.readouterr().out
    assert "would delete /b.md; would unlink 5 link(s) in 1 page(s)" in out


def test_unlink_in_a_page_that_links_on(
    linked: Path, capsys: pytest.CaptureFixture
) -> None:
    assert cli(["delete", "/c.md", "--unlink", "-q"]) == 0
    b = (linked / "b.md").read_text()
    assert "To Gamma.\n" in b and "/c.md" not in b
    out = capsys.readouterr().out
    assert "deleted /c.md; unlinked 1 link(s) in 1 page(s)" in out
    assert "/c.md" not in tracked(linked)


def test_delete_page_nobody_links_to(
    linked: Path, capsys: pytest.CaptureFixture
) -> None:
    assert cli(["delete", "/a.md", "-q"]) == 0
    assert "deleted /a.md; 0 link(s) in 0 page(s)" in capsys.readouterr().out
    assert "/a.md" not in tracked(linked)
    assert "[Alpha](/a.md)" not in (linked / "b.md").read_text()


def test_missing_page_is_an_error(
    linked: Path, caplog: pytest.LogCaptureFixture
) -> None:
    before = tree(linked)
    assert cli(["delete", "/nope.md", "-q"]) == 1
    assert tree(linked) == before
    assert "/nope.md" in caplog.text
