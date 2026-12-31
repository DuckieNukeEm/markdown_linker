"""Thin SQLite wrapper with generic, identifier-validated table access."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Optional, Union

from markdown_linker.sql.schema import (
    COLUMNS,
    CREATE_STATEMENTS,
    ID_MIGRATIONS,
    KEYS,
    MIGRATIONS,
    VIEW_STATEMENTS,
)
from markdown_linker.utils.paths import PathLike

Row = dict[str, Any]
Records = Union[str, int, Sequence[Any], None]
Extra = Optional[tuple[str, Sequence[Any]]]


def _dict_row(cursor: sqlite3.Cursor, row: tuple) -> Row:
    return {col[0]: value for col, value in zip(cursor.description, row)}


class DatabaseError(RuntimeError):
    """The database file can't be opened or isn't SQLite."""


def _open_error(db_path: PathLike, exc: sqlite3.Error) -> DatabaseError:
    return DatabaseError(f"can't open database {db_path}: {exc}")


def connect_read_only(db_path: PathLike) -> sqlite3.Connection:
    """Open an existing database read-only: never creates or changes it.
    Raises DatabaseError if it can't be opened or isn't SQLite."""
    try:
        conn = sqlite3.connect(
            f"{Path(db_path).resolve().as_uri()}?mode=ro", uri=True
        )
        conn.execute("select count(*) from sqlite_master")  # is it SQLite?
    except sqlite3.Error as exc:
        raise _open_error(db_path, exc) from exc
    return conn


def placeholders(count: int) -> str:
    return ", ".join("?" * count)


class SQLite:
    """Connection to the markdown_linker database. Writes need ``commit()``.

    ``in_memory=True`` works on a copy in memory (empty if the file doesn't
    exist yet): for dry runs, so the file is never created or changed.
    Raises DatabaseError if the file can't be opened or isn't SQLite.
    """

    def __init__(self, db_path: PathLike, in_memory: bool = False) -> None:
        self.path = Path(db_path)
        if not self.path.is_absolute():
            raise ValueError(f"SQLITE_DB_PATH must be absolute: {db_path}")
        self.in_memory = in_memory
        try:
            self.conn = self.connect()
            self.init_db()
            self.commit()
        except sqlite3.Error as exc:
            raise _open_error(db_path, exc) from exc

    def __enter__(self) -> SQLite:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def connect(self) -> sqlite3.Connection:
        # Default isolation level: implicit transactions, i.e. no autocommit.
        conn = sqlite3.connect(":memory:" if self.in_memory else self.path)
        if self.in_memory and self.path.is_file():
            source = connect_read_only(self.path)
            source.backup(conn)
            source.close()
        conn.row_factory = _dict_row
        return conn

    def init_db(self) -> None:
        """Create missing tables, add missing columns, then rebuild views
        (views select the migrated columns)."""
        for statement in CREATE_STATEMENTS:
            self.conn.execute(statement)
        for table, column, kind in MIGRATIONS:
            existing = self.sql(f"pragma table_info({table})")
            if column not in {row["name"] for row in existing}:
                self.conn.execute(
                    f"alter table {table} add column {column} {kind}"
                )
        for statement in ID_MIGRATIONS:  # kept on the caller's next commit
            self.conn.execute(statement)
        for statement in VIEW_STATEMENTS:
            self.conn.execute(statement)

    def commit(self) -> None:
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def sql(self, query: str, params: Sequence[Any] = ()) -> list[Row]:
        """Run any SQL with bound parameters and return the rows."""
        return self.conn.execute(query, params).fetchall()

    def read(
        self,
        table: str,
        column: Optional[str] = None,
        records: Records = None,
        extra: Extra = None,
    ) -> list[Row]:
        """Rows of ``table`` where ``column`` matches ``records``.

        ``records`` may be a single value or a list; empty means every row.
        ``extra`` is an additional ``(sql_condition, params)`` pair.
        """
        _check(table)
        conditions, params = [], []
        if column is not None and records not in (None, "", [], ()):
            _check(table, [column])
            values = [records] if isinstance(records, (str, int)) else records
            conditions.append(f"{column} in ({placeholders(len(values))})")
            params.extend(values)
        if extra:
            conditions.append(f"({extra[0]})")
            params.extend(extra[1])
        where = f" where {' and '.join(conditions)}" if conditions else ""
        return self.sql(f"select * from {table}{where} order by rowid", params)

    def write(self, table: str, data: Row) -> None:
        """Insert one row."""
        _check(table, data)
        columns = ", ".join(data)
        self.sql(
            f"insert into {table} ({columns}) values ({placeholders(len(data))})",
            list(data.values()),
        )

    def delete(self, table: str, column: str, value: Any) -> None:
        """Delete rows where ``column = value``."""
        _check(table, [column])
        self.sql(f"delete from {table} where {column} = ?", [value])

    def update(self, table: str, data: Row) -> None:
        """Insert the row, or replace it if its key already exists."""
        _check(table, data)
        keys = KEYS[table]
        changes = [c for c in data if c not in keys]
        action = (
            "do update set " + ", ".join(f"{c} = excluded.{c}" for c in changes)
            if changes
            else "do nothing"
        )
        self.sql(
            f"insert into {table} ({', '.join(data)}) "
            f"values ({placeholders(len(data))}) "
            f"on conflict ({', '.join(keys)}) {action}",
            list(data.values()),
        )

    def read_config(self) -> dict[str, Any]:
        return {row["key"]: row["value"] for row in self.read("config")}


def _check(table: str, columns: Sequence[str] = ()) -> None:
    """Reject identifiers that are not part of the schema (SQL injection)."""
    if table not in COLUMNS:
        raise ValueError(f"unknown table: {table!r}")
    unknown = [c for c in columns if c not in COLUMNS[table]]
    if unknown:
        raise ValueError(f"unknown column(s) for {table}: {unknown!r}")
