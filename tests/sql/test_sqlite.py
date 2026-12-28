"""Tests for markdown_linker.sql.SQLite."""

import sqlite3
from pathlib import Path

import pytest

from markdown_linker.sql import SQLite


@pytest.fixture
def db(tmp_path: Path):
    database = SQLite(tmp_path / "wiki.db")
    yield database
    database.close()


def table_names(path: Path) -> set[str]:
    with sqlite3.connect(path) as conn:
        rows = conn.execute("select name from sqlite_master where type='table'")
        return {name for (name,) in rows}


def test_requires_absolute_path() -> None:
    with pytest.raises(ValueError, match="absolute"):
        SQLite("relative/wiki.db")


def test_creates_database_and_tables(tmp_path: Path) -> None:
    path = tmp_path / "new.db"
    SQLite(path).close()
    assert path.exists()
    assert table_names(path) == {"md_tracker", "linkage", "config", "page_tag"}


def test_opening_existing_database_keeps_data(tmp_path: Path) -> None:
    path = tmp_path / "wiki.db"
    first = SQLite(path)
    first.write("config", {"key": "k", "value": "v"})
    first.commit()
    first.close()
    second = SQLite(path)
    assert second.read_config() == {"k": "v"}
    second.close()


def test_uncommitted_writes_are_not_persisted(tmp_path: Path) -> None:
    path = tmp_path / "wiki.db"
    first = SQLite(path)
    first.write("config", {"key": "k", "value": "v"})
    first.close()
    second = SQLite(path)
    assert second.read_config() == {}
    second.close()


def test_read_whole_table(db: SQLite) -> None:
    db.write("config", {"key": "a", "value": "1"})
    db.write("config", {"key": "b", "value": "2"})
    assert [row["key"] for row in db.read("config")] == ["a", "b"]


def test_read_single_and_multiple_records(db: SQLite) -> None:
    for key in "abc":
        db.write("config", {"key": key, "value": key.upper()})
    assert db.read("config", "key", "b") == [{"key": "b", "value": "B"}]
    keys = [row["key"] for row in db.read("config", "key", ["a", "c"])]
    assert keys == ["a", "c"]


def test_read_with_extra_condition(db: SQLite) -> None:
    for key in "abc":
        db.write("config", {"key": key, "value": key})
    rows = db.read("config", extra=("value <> ?", ("b",)))
    assert [row["key"] for row in rows] == ["a", "c"]


def test_delete_record(db: SQLite) -> None:
    db.write("config", {"key": "a", "value": "1"})
    db.delete("config", "key", "a")
    assert db.read("config") == []


def test_update_inserts_then_replaces(db: SQLite) -> None:
    db.update("config", {"key": "a", "value": "1"})
    db.update("config", {"key": "a", "value": "2"})
    assert db.read("config") == [{"key": "a", "value": "2"}]


def test_sql_runs_custom_query(db: SQLite) -> None:
    db.write("config", {"key": "a", "value": "1"})
    assert db.sql("select count(*) as n from config") == [{"n": 1}]


def test_rejects_unknown_table(db: SQLite) -> None:
    with pytest.raises(ValueError, match="table"):
        db.read("users; drop table config")


def test_rejects_unknown_column(db: SQLite) -> None:
    with pytest.raises(ValueError, match="column"):
        db.write("config", {"key": "a", "evil) values(1);--": "x"})


def test_linkage_unique_key_enforced(db: SQLite) -> None:
    row = {"source_id": "s", "source_to_target_link": "/t.md", "is_backlink": 0}
    db.write("linkage", row)
    with pytest.raises(sqlite3.IntegrityError):
        db.write("linkage", row)


def test_context_manager_closes(tmp_path: Path) -> None:
    with SQLite(tmp_path / "wiki.db") as database:
        database.write("config", {"key": "a", "value": "1"})
        database.commit()
    with pytest.raises(sqlite3.ProgrammingError):
        database.read("config")


def columns(path: Path, table: str) -> list[str]:
    with sqlite3.connect(path) as conn:
        return [row[1] for row in conn.execute(f"pragma table_info({table})")]


def test_old_md_tracker_gains_type_column(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.execute(
            "create table md_tracker (unique_id varchar(32) primary key,"
            " file_path varchar(512) not null, title varchar(128),"
            " creation_datetime text, update_datetime text, tags varchar(256),"
            " links_nbr integer not null default 0,"
            " backlinks_nbr integer not null default 0)"
        )
        conn.execute(
            "insert into md_tracker (unique_id, file_path) values ('a', '/a.md')"
        )
    with SQLite(path) as database:
        (row,) = database.read("md_tracker")
    assert "type" in columns(path, "md_tracker")
    assert "edit_date" in columns(path, "md_tracker")
    assert row["unique_id"] == "a" and row["edit_date"] is None
    assert (row["unique_id"], row["type"]) == ("a", None)


def test_old_mind_map_id_is_renamed(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    old, new = "backlinks-mind-map", "markdown_linker-mind-map"
    with SQLite(path) as database:
        database.update("md_tracker", {"unique_id": old, "file_path": "/m.md"})
        database.update(
            "linkage",
            {
                "source_id": "a",
                "source_to_target_link": "/m.md",
                "is_backlink": 0,
                "target_id": old,
            },
        )
        database.update("page_tag", {"page_id": old, "tag": "x"})
        database.commit()
    with SQLite(path) as database:
        database.commit()
    with sqlite3.connect(path) as conn:
        ids = conn.execute(
            "select unique_id from md_tracker union all"
            " select target_id from linkage union all"
            " select page_id from page_tag"
        ).fetchall()
    assert ids == [(new,)] * 3


def test_old_mind_map_view_is_replaced(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    SQLite(path).close()
    with sqlite3.connect(path) as conn:
        conn.execute("drop view mind_map")
        conn.execute("create view mind_map as select 1 as stale")
    SQLite(path).close()
    assert columns(path, "mind_map") == [
        "source_id",
        "source_title",
        "source_type",
        "source_path",
        "source_tags",
        "target",
        "target_title",
        "target_type",
        "target_path",
        "target_tags",
        "link_type",
    ]
