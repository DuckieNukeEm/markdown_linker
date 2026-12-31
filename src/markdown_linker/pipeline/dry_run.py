"""--dry-run report: which pages and table rows a run would change.

A dry run makes every DB change inside one transaction and never commits, so
the tables are snapshotted before and after the pipeline (same connection) and
diffed. Pages are compared with their file on disk. Nothing here writes.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Optional

from markdown_linker.book import Book
from markdown_linker.markdown import Page
from markdown_linker.sql import SQLite
from markdown_linker.sql.schema import KEYS
from markdown_linker.yaml import parse_front_matter, yaml_splitter

# Tables reported, in output order. config is left out: LAST_RUN and
# LAST_UPDATE change on every run.
TABLES = ("md_tracker", "linkage", "page_tag")
# Every touched row gets new timestamps; they alone are not a change.
IGNORED = frozenset({"update_datetime", "creation_datetime"})
_ACTIONS = ("insert", "update", "delete")
HEADER = "DRY RUN: no pages written, no database changes kept."

Snapshot = Mapping[str, Mapping[tuple, Mapping[str, Any]]]


@dataclass(frozen=True)
class TableChange:
    """One row: ``changes`` is ((column, old, new), ...); None when absent."""

    table: str
    action: str
    key: str
    changes: tuple[tuple[str, Any, Any], ...]


@dataclass(frozen=True)
class PageChange:
    path: str
    lines: tuple[str, ...]


@dataclass
class DryRunReport:
    """Filled by ``main.run(..., report=...)`` during a dry run."""

    pages: list[PageChange] = field(default_factory=list)
    tables: list[TableChange] = field(default_factory=list)
    untyped: list[str] = field(default_factory=list)


# ---- tables ----------------------------------------------------------------


def snapshot(db: SQLite) -> dict[str, dict[tuple, dict[str, Any]]]:
    """{table: {key tuple: row}} for every reported table."""
    return {
        table: {
            tuple(row[k] for k in KEYS[table]): row
            for row in db.sql(f"select * from {table}")  # names are constants
        }
        for table in TABLES
    }


def _key(table: str, key: tuple) -> str:
    return "  ".join(f"{col}={val}" for col, val in zip(KEYS[table], key))


def _columns(table: str, row: Mapping[str, Any]) -> list[str]:
    return [c for c in row if c not in IGNORED and c not in KEYS[table]]


def _row_change(
    table: str, key: tuple, old: Optional[Mapping], new: Optional[Mapping]
) -> Optional[TableChange]:
    if old is None:
        cols = _columns(table, new)
        return TableChange(
            table,
            "insert",
            _key(table, key),
            tuple((c, None, new[c]) for c in cols),
        )
    if new is None:
        cols = _columns(table, old)
        return TableChange(
            table,
            "delete",
            _key(table, key),
            tuple((c, old[c], None) for c in cols),
        )
    diffs = tuple(
        (c, old[c], new[c])
        for c in _columns(table, new)
        if old.get(c) != new[c]
    )
    return (
        TableChange(table, "update", _key(table, key), diffs) if diffs else None
    )


def diff_tables(before: Snapshot, after: Snapshot) -> list[TableChange]:
    """Inserted, updated and deleted rows, by table, action, then key."""
    changes = []
    for table in [t for t in TABLES if t in before or t in after]:
        old_rows, new_rows = before.get(table, {}), after.get(table, {})
        for key in sorted(set(old_rows) | set(new_rows), key=str):
            change = _row_change(
                table, key, old_rows.get(key), new_rows.get(key)
            )
            if change:
                changes.append(change)
    return sorted(
        changes, key=lambda c: (TABLES.index(c.table), _ACTIONS.index(c.action))
    )


# ---- pages -----------------------------------------------------------------


def _backlink_lines(
    old: Mapping[str, str], new: Mapping[str, str]
) -> list[str]:
    lines = []
    for path in sorted(set(old) | set(new)):
        if path not in old:
            lines.append(f"+ backlink  [{new[path]}]({path})")
        elif path not in new:
            lines.append(f"- backlink  [{old[path]}]({path})")
        elif old[path] != new[path]:
            lines.append(
                f"~ backlink  [{new[path]}]({path})  "
                f'title "{old[path]}" -> "{new[path]}"'
            )
    return lines


def _front_matter_lines(
    old: Mapping[str, Any], new: Mapping[str, Any]
) -> list[str]:
    """Keys added (id/backlink/lock) and values changed (tag case). The tool
    never removes front matter keys."""
    lines = []
    added = sorted(k for k in new if k not in old)
    if added:
        lines.append(f"~ front matter  adds {', '.join(added)}")
    for key in [k for k in new if k in old and old[k] != new[k]]:
        lines.append(f'~ front matter  {key} "{old[key]}" -> "{new[key]}"')
    return lines


def diff_page(page: Page) -> tuple[str, ...]:
    """What saving ``page`` would change, compared with its file on disk."""
    with open(page.path, encoding="utf-8", newline="") as handle:
        text = handle.read()
    on_disk = parse_front_matter(yaml_splitter(text)[0])  # dates as strings
    disk_page = Page.load(page.rel_path, page.root_dir)  # tags as written
    lines = _backlink_lines(disk_page.backlinks, page.backlinks)
    lines += _front_matter_lines(on_disk, page.front_matter)
    return tuple(lines) or ("~ rewritten (layout only)",)


def fill_report(
    report: DryRunReport,
    book: Book,
    changed: Iterable[str],
    generated: Mapping[str, str],
    before: Snapshot,
    after: Snapshot,
) -> None:
    """Add the page and table changes of one dry run to ``report``.
    ``generated`` is {path: line} for pages that are not wiki pages."""
    for path in changed:
        lines = (
            (generated[path],)
            if path in generated
            else diff_page(book.pages_by_path[path])
        )
        report.pages.append(PageChange(path, lines))
    report.tables.extend(diff_tables(before, after))


# ---- output ----------------------------------------------------------------


def _row_line(change: TableChange) -> str:
    if change.action == "update":
        cols = [f"{c} {old} -> {new}" for c, old, new in change.changes]
    else:
        index = 1 if change.action == "delete" else 2
        cols = [f"{item[0]}={item[index]}" for item in change.changes]
    return "  ".join([f"    {change.action}", change.key, *cols])


def _page_section(pages: list[PageChange]) -> list[str]:
    if not pages:
        return ["Pages: none"]
    lines = [f"Pages: {len(pages)} would change"]
    for page in pages:
        lines.append(f"  {page.path}")
        lines += [f"    {line}" for line in page.lines]
    return lines


def _untyped_section(paths: list[str]) -> list[str]:
    if not paths:
        return []
    return [
        "",
        f"Pages without a type: {len(paths)} (a real run would ask, or fail "
        "without a terminal)",
        *(f"  {path}" for path in paths),
    ]


def _table_section(tables: list[TableChange]) -> list[str]:
    if not tables:
        return ["Tables: none"]
    rows = len(tables)
    lines = [f"Tables: {rows} row{'' if rows == 1 else 's'} would change"]
    for table in TABLES:
        table_rows = [c for c in tables if c.table == table]
        if table_rows:
            lines.append(f"  {table}")
            lines += [_row_line(c) for c in table_rows]
    return lines


def render(report: DryRunReport) -> str:
    lines = [HEADER, "", *_page_section(report.pages)]
    lines += _untyped_section(report.untyped)
    lines += ["", *_table_section(report.tables)]
    return "\n".join(lines)
