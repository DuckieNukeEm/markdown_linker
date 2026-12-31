"""Tests for markdown_linker.book.Book."""

from pathlib import Path

import pytest

from markdown_linker.book import Book, DuplicateIdError
from markdown_linker.sql import PageDB, SQLite


def page_text(
    uid: str, title: str, body: str = "", tags: str = "t", kind: str = ""
) -> str:
    type_line = f"type: {kind}\n" if kind else ""
    return (
        f"---\nid: {uid}\ntitle: {title}\ntags: {tags}\n{type_line}"
        f"backlink: true\nlock: false\n---\n{body}"
    )


def write(root: Path, rel: str, text: str) -> str:
    path = root / rel.lstrip("/")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return str(path)


@pytest.fixture
def wiki(tmp_path: Path) -> Path:
    root = tmp_path / "wiki"
    write(root, "/a.md", page_text("a", "Alpha", "[B](/b.md)\n"))
    write(root, "/b.md", page_text("b", "Beta"))
    return root


@pytest.fixture
def page_db(tmp_path: Path):
    database = SQLite(tmp_path / "wiki.db")
    yield PageDB(database)
    database.close()


def test_populate_binds_pages_by_wiki_path(wiki: Path) -> None:
    book = Book([str(wiki / "a.md"), "/b.md"], str(wiki))
    book.populate()
    assert sorted(book.pages_by_path) == ["/a.md", "/b.md"]


def test_populate_skips_bad_front_matter(wiki: Path) -> None:
    write(wiki, "/bad.md", "---\ntags: a: b\n---\n")
    book = Book(["/a.md", "/bad.md"], str(wiki))
    book.populate()
    assert list(book.pages_by_path) == ["/a.md"]
    assert book.skipped == ["/bad.md"]


def test_get_page_by_id_path_and_unopened_file(wiki: Path) -> None:
    book = Book(["/a.md"], str(wiki))
    book.populate()
    assert book.get_page("a").rel_path == "/a.md"
    assert book.get_page("/a.md").unique_id == "a"
    opened = book.get_page("/b.md")
    assert opened.unique_id == "b"
    assert "/b.md" in book.pages_by_path


def test_get_page_missing_returns_none(wiki: Path) -> None:
    book = Book([], str(wiki))
    assert book.get_page("/nope.md") is None


def test_check_ids_raises_on_duplicates(wiki: Path) -> None:
    write(wiki, "/copy.md", page_text("a", "Copy"))
    book = Book(["/a.md", "/copy.md"], str(wiki))
    book.populate()
    with pytest.raises(DuplicateIdError, match="a: /a.md, /copy.md"):
        book.check_ids()


def test_get_page_raises_when_opened_page_duplicates_id(wiki: Path) -> None:
    write(wiki, "/copy.md", page_text("a", "Copy"))
    book = Book(["/a.md"], str(wiki))
    book.populate()
    with pytest.raises(DuplicateIdError):
        book.get_page("/copy.md")


def test_links_on_disk_maps_ids_to_links(wiki: Path) -> None:
    book = Book(["/a.md", "/b.md"], str(wiki))
    book.populate()
    assert book.links_on_disk() == {"a": {"/b.md": "B"}, "b": {}}
    assert book.links_on_disk(["b"]) == {"b": {}}


def test_save_updates_writes_only_changed_pages(wiki: Path) -> None:
    book = Book(["/a.md", "/b.md"], str(wiki))
    book.populate()
    book.get_page("b").link_add("/a.md", "Alpha", backlink=True)
    assert book.save_updates() == ["/b.md"]
    assert "- [Alpha](/a.md)" in (wiki / "b.md").read_text()
    assert book.save_updates() == []


def test_save_updates_dry_run_writes_nothing(wiki: Path) -> None:
    book = Book(["/b.md"], str(wiki))
    book.populate()
    before = (wiki / "b.md").read_text()
    book.get_page("b").link_add("/a.md", "Alpha", backlink=True)
    assert book.save_updates(dry_run=True) == ["/b.md"]
    assert (wiki / "b.md").read_text() == before


def test_validate_creates_and_updates_md_tracker(
    wiki: Path, page_db: PageDB
) -> None:
    book = Book(["/a.md"], str(wiki))
    book.populate()
    book.validate(page_db)
    (row,) = page_db.pull_md(["a"])
    assert (row["file_path"], row["title"], row["tags"]) == (
        "/a.md",
        "Alpha",
        "t",
    )
    book.get_page("a").front_matter["title"] = "Alpha 2"
    book.validate(page_db)
    assert page_db.pull_md(["a"])[0]["title"] == "Alpha 2"


def test_validate_refreshes_counts_when_only_counts_differ(
    wiki: Path, page_db: PageDB
) -> None:
    book = Book(["/a.md"], str(wiki))
    book.populate()
    book.validate(page_db)
    page_db.update_links("a", "/b.md", is_backlink=False, status="Valid")
    book.validate(page_db)
    assert page_db.pull_md(["a"])[0]["links_nbr"] == 1


def test_validate_stores_page_type(wiki: Path, page_db: PageDB) -> None:
    write(wiki, "/q.md", page_text("q", "Quote", kind=" Quote "))
    book = Book(["/q.md"], str(wiki))
    book.populate()
    book.validate(page_db)
    assert page_db.pull_md(["q"])[0]["type"] == "quote"


def test_validate_updates_changed_type(wiki: Path, page_db: PageDB) -> None:
    write(wiki, "/q.md", page_text("q", "Quote", kind="quote"))
    book = Book(["/q.md"], str(wiki))
    book.populate()
    book.validate(page_db)
    book.get_page("q").front_matter["type"] = "note"
    book.validate(page_db)
    assert page_db.pull_md(["q"])[0]["type"] == "note"


def test_validate_unknown_type_is_null_with_warning(
    wiki: Path, page_db: PageDB, caplog: pytest.LogCaptureFixture
) -> None:
    write(wiki, "/q.md", page_text("q", "Quote", kind="essay"))
    book = Book(["/q.md"], str(wiki))
    book.populate()
    book.validate(page_db)
    assert page_db.pull_md(["q"])[0]["type"] is None
    assert "unknown type 'essay' in /q.md" in caplog.text


def test_validate_uses_given_page_types(wiki: Path, page_db: PageDB) -> None:
    write(wiki, "/q.md", page_text("q", "Quote", kind="essay"))
    book = Book(["/q.md"], str(wiki), page_types=("essay",))
    book.populate()
    book.validate(page_db)
    assert page_db.pull_md(["q"])[0]["type"] == "essay"


def test_excluded_page_is_never_opened(wiki: Path) -> None:
    write(wiki, "/map.md", "---\ntitle: Mind Map\n---\n")
    book = Book(["/a.md", "/map.md"], str(wiki), excluded=("/map.md",))
    book.populate()
    assert list(book.pages_by_path) == ["/a.md"]
    assert book.get_page("/map.md") is None


def test_validate_stores_front_matter_date(wiki: Path, page_db: PageDB) -> None:
    text = page_text("d", "Dated").replace(
        "tags: t\n", "tags: t\ndate: 2026-10-11T17:12:13.033Z\n"
    )
    write(wiki, "/d.md", text)
    book = Book(["/d.md", "/b.md"], str(wiki))
    book.populate()
    book.validate(page_db)
    assert page_db.pull_md(["d"])[0]["edit_date"] == "2026-10-11T17:12:13.033Z"
    assert page_db.pull_md(["b"])[0]["edit_date"] is None
    write(wiki, "/d.md", text.replace("2026-10-11", "2026-12-01"))
    book = Book(["/d.md"], str(wiki))
    book.populate()
    book.validate(page_db)
    assert page_db.pull_md(["d"])[0]["edit_date"].startswith("2026-12-01")
