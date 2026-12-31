"""TAG_PAGES_DIR: one generated, locked page per tag."""

from pathlib import Path

import pytest
from conftest import md_page

from markdown_linker.config.settings import SettingsError, resolve
from markdown_linker.generated.tag_pages import render_tag_page, slug
from markdown_linker.main import cli
from markdown_linker.sql import PageDB, SQLite


@pytest.fixture
def tagged(site) -> Path:
    root = site("TAG_PAGES_DIR: tags\n")
    (root / "a.md").write_text(
        md_page(
            "a", "Alpha", "[B](/b.md)\n", "tags: [python, Machine Learning]\n"
        )
    )
    (root / "b.md").write_text(md_page("b", "Beta", "", "tags: python\n"))
    (root / "tags").mkdir()
    (root / "tags" / "mine.md").write_text(md_page("m", "My notes"))
    return root


def db_tags(root: Path) -> set:
    with SQLite(root.parent / "wiki.db") as database:
        rows = database.sql("select distinct tag from page_tag")
    return {row["tag"] for row in rows}


def test_slug() -> None:
    assert slug("Machine Learning") == "machine-learning"
    assert slug("C++") == "c"
    assert slug("++") == "tag"


def test_render_lists_pages_by_title() -> None:
    text = render_tag_page({"python": [("/b.md", "Beta"), ("/a.md", "Alpha")]})
    assert "id: markdown_linker-tag-python\n" in text
    assert "lock: true\n" in text and "backlink: false\n" in text
    assert "title: 'Tag: python'\n" in text
    assert text.endswith("- [Alpha](/a.md)\n- [Beta](/b.md)\n")


def test_render_groups_tags_that_share_a_slug() -> None:
    text = render_tag_page(
        {"Python": [("/a.md", "Alpha")], "python": [("/b.md", "Beta")]}
    )
    assert "## Python\n\n- [Alpha](/a.md)\n\n## python\n\n- [Beta]" in text


def test_run_writes_one_page_per_tag(tagged: Path) -> None:
    assert cli(["-q"]) == 0
    written = {p.name for p in (tagged / "tags").iterdir()} - {"mine.md"}
    assert written == {"python.md", "machine-learning.md"}
    assert len(written) == len(db_tags(tagged))
    python = (tagged / "tags" / "python.md").read_text()
    assert "- [Alpha](/a.md)\n- [Beta](/b.md)\n" in python
    with SQLite(tagged.parent / "wiki.db") as database:
        paths = {r["file_path"] for r in PageDB(database).pull_md()}
    assert paths == {"/a.md", "/b.md"}  # the folder is not read
    assert "/tags/" not in (tagged / "a.md").read_text()  # no backlinks


def test_unchanged_tag_pages_are_not_rewritten(tagged: Path) -> None:
    assert cli(["-q"]) == 0
    page = tagged / "tags" / "python.md"
    stamp = page.stat().st_mtime_ns
    assert cli(["--validate-database", "-q"]) == 0
    assert page.stat().st_mtime_ns == stamp


def test_stale_tag_pages_are_removed_but_not_user_pages(
    tagged: Path,
) -> None:
    assert cli(["-q"]) == 0
    (tagged / "tags" / "bad.md").write_text("---\nid: [\n---\n")
    (tagged / "a.md").write_text(md_page("a", "Alpha", "", "tags: python\n"))
    assert cli(["--validate-database", "-q"]) == 0
    assert not (tagged / "tags" / "machine-learning.md").exists()
    assert (tagged / "tags" / "mine.md").exists()
    assert (tagged / "tags" / "bad.md").exists()
    assert (tagged / "tags" / "python.md").exists()


def test_dry_run_reports_tag_pages(
    tagged: Path, capsys: pytest.CaptureFixture
) -> None:
    assert cli(["--dry-run", "-q"]) == 0
    assert not (tagged / "tags" / "python.md").exists()
    out = capsys.readouterr().out
    assert "/tags/python.md" in out and "~ tag page written" in out


@pytest.mark.parametrize("value", ["/", ".", 3])
def test_tag_pages_dir_must_be_a_folder_under_root(value) -> None:
    with pytest.raises(SettingsError, match="TAG_PAGES_DIR"):
        resolve({"TAG_PAGES_DIR": value}, {}, {})


def test_tag_pages_dir_is_a_wiki_path() -> None:
    assert resolve({"TAG_PAGES_DIR": "tags/"}, {}, {})["TAG_PAGES_DIR"] == (
        "/tags"
    )
