"""Tests for markdown_linker.sql.PageDB."""

from pathlib import Path

import pytest

from markdown_linker.sql import PageDB, SQLite


@pytest.fixture
def page_db(tmp_path: Path):
    database = SQLite(tmp_path / "wiki.db")
    yield PageDB(database)
    database.close()


def add_page(page_db: PageDB, uid: str, path: str, title: str = "") -> None:
    page_db.update_md(uid, path, title or uid.upper(), "2024-01-01", ["a", "b"])


def link(page_db: PageDB, source: str, target: str, backlink: bool = False):
    page_db.update_links(source, target, is_backlink=backlink, status="Valid")


# ---------------------------------------------------------------------------
# md_tracker
# ---------------------------------------------------------------------------


def test_update_md_creates_record(page_db: PageDB) -> None:
    add_page(page_db, "a", "/a.md", "Alpha")
    (row,) = page_db.pull_md(["a"])
    assert row["file_path"] == "/a.md"
    assert row["title"] == "Alpha"
    assert row["tags"] == "a, b"
    assert row["creation_datetime"] == "2024-01-01"
    assert row["update_datetime"]
    assert (row["links_nbr"], row["backlinks_nbr"]) == (0, 0)


def test_update_md_without_creation_date_uses_now(page_db: PageDB) -> None:
    page_db.update_md("a", "/a.md", "A", None, [])
    assert page_db.pull_md(["a"])[0]["creation_datetime"]


def test_update_md_updates_existing_record(page_db: PageDB) -> None:
    add_page(page_db, "a", "/a.md", "Alpha")
    add_page(page_db, "a", "/moved/a.md", "Alpha 2")
    rows = page_db.pull_md()
    assert len(rows) == 1
    assert rows[0]["file_path"] == "/moved/a.md"
    assert rows[0]["title"] == "Alpha 2"


def test_update_md_stores_tags_as_text_and_rows(page_db: PageDB) -> None:
    page_db.update_md("a", "/a.md", "A", "2024", ["ml", "AI"])
    assert page_db.pull_md(["a"])[0]["tags"] == "ml, AI"
    assert page_db.pull_tags("a") == ["ml", "AI"]


def test_update_md_replaces_tags(page_db: PageDB) -> None:
    page_db.update_md("a", "/a.md", "A", None, ["x", "y"])
    page_db.update_md("a", "/a.md", "A", None, ["y", "z"])
    assert page_db.pull_tags("a") == ["y", "z"]


def test_update_md_without_tags(page_db: PageDB) -> None:
    page_db.update_md("a", "/a.md", "A", None, [])
    assert page_db.pull_md(["a"])[0]["tags"] is None
    assert page_db.pull_tags("a") == []


def test_pull_md_by_id_or_path(page_db: PageDB) -> None:
    add_page(page_db, "a", "/a.md")
    add_page(page_db, "b", "/b.md")
    add_page(page_db, "c", "/c.md")
    ids = {row["unique_id"] for row in page_db.pull_md(["a", "/c.md"])}
    assert ids == {"a", "c"}


def test_pull_md_empty_returns_whole_table(page_db: PageDB) -> None:
    add_page(page_db, "a", "/a.md")
    add_page(page_db, "b", "/b.md")
    assert len(page_db.pull_md([])) == 2
    assert len(page_db.pull_md(None)) == 2


def test_delete_md_by_path(page_db: PageDB) -> None:
    add_page(page_db, "a", "/a.md")
    page_db.delete_md("/a.md")
    assert page_db.pull_md() == []
    assert page_db.pull_tags("a") == []


def test_add_counts(page_db: PageDB) -> None:
    add_page(page_db, "a", "/a.md")
    link(page_db, "a", "/b.md")
    link(page_db, "a", "/c.md")
    link(page_db, "a", "/d.md", backlink=True)
    page_db.add_counts(["a"])
    row = page_db.pull_md(["a"])[0]
    assert (row["links_nbr"], row["backlinks_nbr"]) == (2, 1)


# ---------------------------------------------------------------------------
# linkage
# ---------------------------------------------------------------------------


def test_update_links_creates_and_resolves_target_id(page_db: PageDB) -> None:
    add_page(page_db, "b", "/b.md")
    link(page_db, "a", "/b.md#section")
    (row,) = page_db.db.read("linkage")
    assert row["target_id"] == "b"
    assert row["status"] == "Valid"
    assert row["is_backlink"] == 0


def test_update_links_unknown_target_has_null_id(page_db: PageDB) -> None:
    page_db.update_links(
        "a", "https://x.org", is_backlink=False, status="https"
    )
    assert page_db.db.read("linkage")[0]["target_id"] is None


def test_update_links_updates_existing_row(page_db: PageDB) -> None:
    page_db.update_links("a", "/b.md", is_backlink=False, status="Broken")
    add_page(page_db, "b", "/b.md")
    page_db.update_links(
        "a", "/b.md", is_backlink=False, can_backlink=True, status="Valid"
    )
    (row,) = page_db.db.read("linkage")
    assert (row["status"], row["can_backlink"], row["target_id"]) == (
        "Valid",
        1,
        "b",
    )


def test_update_links_link_and_backlink_are_separate_rows(
    page_db: PageDB,
) -> None:
    link(page_db, "a", "/b.md")
    link(page_db, "a", "/b.md", backlink=True)
    assert len(page_db.db.read("linkage")) == 2


def test_update_links_delete(page_db: PageDB) -> None:
    link(page_db, "a", "/b.md")
    link(page_db, "a", "/b.md", backlink=True)
    page_db.update_links("a", "/b.md", is_backlink=True, delete=True)
    (row,) = page_db.db.read("linkage")
    assert row["is_backlink"] == 0


def test_update_links_delete_missing_is_noop(page_db: PageDB) -> None:
    page_db.update_links("a", "/b.md", is_backlink=False, delete=True)
    assert page_db.db.read("linkage") == []


def test_pull_links(page_db: PageDB) -> None:
    add_page(page_db, "a", "/a.md", "Alpha")
    add_page(page_db, "b", "/b.md", "Beta")
    link(page_db, "a", "/b.md")
    link(page_db, "a", "https://x.org")
    link(page_db, "a", "/z.md", backlink=True)
    assert page_db.pull_links(["a"]) == {
        "a": {"/b.md": "Beta", "https://x.org": None}
    }


def test_pull_backlinks(page_db: PageDB) -> None:
    add_page(page_db, "a", "/a.md", "Alpha")
    add_page(page_db, "b", "/b.md", "Beta")
    link(page_db, "b", "/a.md", backlink=True)  # b's backlinks list a
    assert page_db.pull_backlinks(["a"]) == {"a": {"/b.md": "Beta"}}


# ---------------------------------------------------------------------------
# sync_links / deleted-page queries
# ---------------------------------------------------------------------------


def test_pull_sync_rows_returns_links_and_backlinks_with_source_path(
    page_db: PageDB,
) -> None:
    add_page(page_db, "a", "/a.md")
    add_page(page_db, "b", "/b.md")
    link(page_db, "a", "/b.md")  # A links to B
    link(page_db, "b", "/a.md", backlink=True)  # B's backlinks list A
    rows = page_db.pull_sync_rows(["a"])
    links = [r for r in rows if r["is_backlink"] == 0]
    backs = [r for r in rows if r["is_backlink"] == 1]
    assert [(r["unique_id"], r["source_to_target_link"]) for r in links] == [
        ("a", "/b.md")
    ]
    assert [(r["unique_id"], r["file_path"]) for r in backs] == [("a", "/b.md")]


def test_pull_sync_rows_skips_pages_without_links(page_db: PageDB) -> None:
    add_page(page_db, "a", "/a.md")
    assert page_db.pull_sync_rows(["a"]) == []


def test_pull_deleted_page_rows_for_deleted_file(page_db: PageDB) -> None:
    add_page(page_db, "d", "/d.md")
    add_page(page_db, "x", "/x.md")
    link(page_db, "d", "/x.md")  # D links to X
    link(page_db, "d", "/y.md", backlink=True)  # D's own backlinks
    link(page_db, "x", "/d.md", backlink=True)  # X's backlinks list D
    rows = page_db.pull_deleted_page_rows(["/d.md"])
    got = {
        (r["file_path"], r["source_to_target_link"], r["is_backlink"])
        for r in rows
    }
    assert got == {
        ("/d.md", "/x.md", 0),
        ("/d.md", "/y.md", 1),
        ("/x.md", "/d.md", 1),
    }


def test_queries_with_no_ids_return_empty(page_db: PageDB) -> None:
    add_page(page_db, "a", "/a.md")
    link(page_db, "a", "/b.md")
    assert page_db.pull_sync_rows([]) == []
    assert page_db.pull_links([]) == {}


def test_commit_persists(tmp_path: Path) -> None:
    path = tmp_path / "wiki.db"
    database = SQLite(path)
    PageDB(database).update_md("a", "/a.md", "A", None, [])
    PageDB(database).commit()
    database.close()
    with SQLite(path) as reopened:
        assert len(PageDB(reopened).pull_md()) == 1


def test_save_config_stores_json_and_overwrites(page_db: PageDB) -> None:
    page_db.save_config({"A": [1, "x"], "B": True})
    page_db.save_config({"B": False})
    assert page_db.db.read_config() == {"A": '[1, "x"]', "B": "false"}
    assert page_db.load_config() == {"A": [1, "x"], "B": False}


def test_last_update_is_none_for_empty_database(page_db: PageDB) -> None:
    assert page_db.last_update() is None


def test_last_update_is_newest_of_both_tables(page_db: PageDB) -> None:
    add_page(page_db, "a", "/a.md")
    link(page_db, "a", "/b.md")
    page_db.db.sql(
        "update md_tracker set update_datetime = ?",
        ["2030-01-01T00:00:00+00:00"],
    )
    page_db.db.sql(
        "update linkage set update_datetime = ?", ["2031-06-01T00:00:00+00:00"]
    )
    assert page_db.last_update().isoformat() == "2031-06-01T00:00:00+00:00"
    page_db.db.sql(
        "update md_tracker set update_datetime = ?",
        ["2032-01-01T00:00:00+00:00"],
    )
    assert page_db.last_update().year == 2032


def test_last_update_prefers_config_stamp(page_db: PageDB) -> None:
    add_page(page_db, "a", "/a.md")
    page_db.db.sql(
        "update md_tracker set update_datetime = ?",
        ["2032-01-01T00:00:00+00:00"],
    )
    page_db.save_config({"LAST_UPDATE": "2030-05-05T10:00:00.123456+00:00"})
    assert (
        page_db.last_update().isoformat() == "2030-05-05T10:00:00.123456+00:00"
    )


def test_stamp_last_update_keeps_microseconds(page_db: PageDB) -> None:
    page_db.stamp_last_update()
    stamp = page_db.load_config()["LAST_UPDATE"]
    assert "." in stamp
    assert page_db.last_update().isoformat() == stamp


def test_delete_config_removes_existing_keys(page_db: PageDB) -> None:
    page_db.save_config({"A": 1, "B": 2, "C": 3})
    assert page_db.delete_config(["A"]) == ["A"]
    assert page_db.delete_config(["B", "MISSING", "C"]) == ["B", "C"]
    assert page_db.load_config() == {}


def test_mind_map_has_link_edges_and_tag_nodes(page_db: PageDB) -> None:
    page_db.update_md("a", "/a.md", "A", None, ["ml"])
    page_db.update_md("b", "/b.md", "B", None, ["ml", "ai"])
    link(page_db, "a", "/b.md")
    link(page_db, "a", "/ghost.md")  # no target page: not an edge
    link(page_db, "a", "/a.md")  # self link: not an edge
    link(page_db, "b", "/a.md", backlink=True)  # backlinks mirror links
    edges = {
        (r["source_id"], r["target"], r["link_type"])
        for r in page_db.pull_mind_map()
    }
    assert edges == {
        ("a", "b", "linked"),
        ("a", "ml", "tag"),
        ("b", "ml", "tag"),
        ("b", "ai", "tag"),
    }


def test_update_md_stores_page_type(page_db: PageDB) -> None:
    page_db.update_md("a", "/a.md", "A", None, [], page_type="quote")
    page_db.update_md("b", "/b.md", "B", None, [])
    assert page_db.pull_md(["a"])[0]["type"] == "quote"
    assert page_db.pull_md(["b"])[0]["type"] is None


def test_mind_map_carries_titles_and_types(page_db: PageDB) -> None:
    page_db.update_md(
        "a", "/a.md", "Maxim", None, ["writing"], page_type="note"
    )
    page_db.update_md("b", "/b.md", "Book", None, [], page_type="quote")
    link(page_db, "a", "/b.md")
    cols = (
        "source_id",
        "source_title",
        "source_type",
        "target",
        "target_title",
        "target_type",
        "link_type",
    )
    rows = {tuple(r[c] for c in cols) for r in page_db.pull_mind_map()}
    assert rows == {
        ("a", "Maxim", "note", "b", "Book", "quote", "linked"),
        ("a", "Maxim", "note", "writing", None, None, "tag"),
    }
