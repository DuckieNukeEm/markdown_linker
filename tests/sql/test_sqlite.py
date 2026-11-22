"""Tests for backlinks.sql.SQLlite."""

import sqlite3
from pathlib import Path

import pytest

from backlinks.sql import SQLlite


@pytest.fixture
def db(tmp_path: Path):
    database = SQLlite(tmp_path / "wiki.db")
    yield database
    database.close()


def table_names(path: Path) -> set[str]:
    with sqlite3.connect(path) as conn:
        rows = conn.execute("select name from sqlite_master where type='table'")
        return {name for (name,) in rows}


def test_requires_absolute_path() -> None:
    with pytest.raises(ValueError, match="absolute"):
        SQLlite("relative/wiki.db")


def test_creates_database_and_tables(tmp_path: Path) -> None:
    path = tmp_path / "new.db"
    SQLlite(path).close()
    assert path.exists()
    assert table_names(path) == {"md_tracker", "linkage", "config", "page_tag"}


def test_opening_existing_database_keeps_data(tmp_path: Path) -> None:
    path = tmp_path / "wiki.db"
    first = SQLlite(path)
    first.write("config", {"key": "k", "value": "v"})
    first.commit()
    first.close()
    second = SQLlite(path)
    assert second.read_config() == {"k": "v"}
    second.close()


def test_uncommitted_writes_are_not_persisted(tmp_path: Path) -> None:
    path = tmp_path / "wiki.db"
    first = SQLlite(path)
    first.write("config", {"key": "k", "value": "v"})
    first.close()
    second = SQLlite(path)
    assert second.read_config() == {}
    second.close()


def test_read_whole_table(db: SQLlite) -> None:
    db.write("config", {"key": "a", "value": "1"})
    db.write("config", {"key": "b", "value": "2"})
    assert [row["key"] for row in db.read("config")] == ["a", "b"]


def test_read_single_and_multiple_records(db: SQLlite) -> None:
    for key in "abc":
        db.write("config", {"key": key, "value": key.upper()})
    assert db.read("config", "key", "b") == [{"key": "b", "value": "B"}]
    keys = [row["key"] for row in db.read("config", "key", ["a", "c"])]
    assert keys == ["a", "c"]


def test_read_with_extra_condition(db: SQLlite) -> None:
    for key in "abc":
        db.write("config", {"key": key, "value": key})
    rows = db.read("config", extra=("value <> ?", ("b",)))
    assert [row["key"] for row in rows] == ["a", "c"]


def test_delete_record(db: SQLlite) -> None:
    db.write("config", {"key": "a", "value": "1"})
    db.delete("config", "key", "a")
    assert db.read("config") == []


def test_update_inserts_then_replaces(db: SQLlite) -> None:
    db.update("config", {"key": "a", "value": "1"})
    db.update("config", {"key": "a", "value": "2"})
    assert db.read("config") == [{"key": "a", "value": "2"}]


def test_sql_runs_custom_query(db: SQLlite) -> None:
    db.write("config", {"key": "a", "value": "1"})
    assert db.sql("select count(*) as n from config") == [{"n": 1}]


def test_rejects_unknown_table(db: SQLlite) -> None:
    with pytest.raises(ValueError, match="table"):
        db.read("users; drop table config")


def test_rejects_unknown_column(db: SQLlite) -> None:
    with pytest.raises(ValueError, match="column"):
        db.write("config", {"key": "a", "evil) values(1);--": "x"})


def test_linkage_unique_key_enforced(db: SQLlite) -> None:
    row = {"source_id": "s", "source_to_target_link": "/t.md", "is_backlink": 0}
    db.write("linkage", row)
    with pytest.raises(sqlite3.IntegrityError):
        db.write("linkage", row)


def test_context_manager_closes(tmp_path: Path) -> None:
    with SQLlite(tmp_path / "wiki.db") as database:
        database.write("config", {"key": "a", "value": "1"})
        database.commit()
    with pytest.raises(sqlite3.ProgrammingError):
        database.read("config")
