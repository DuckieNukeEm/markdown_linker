"""``markdown_linker report``: what needs fixing in the wiki, from the database.

Read-only. Four checks, each a count plus a sorted list; the database is as
fresh as the last run.
"""

from __future__ import annotations

import json
from pathlib import Path

from markdown_linker.generated.mind_map import MIND_MAP_ID
from markdown_linker.sql import connect_read_only

# (key, title, query returning one text column, sorted). The key is stable:
# --json and --fail-on use it. The generated mind map page is left out: it
# is locked, untyped and links to nothing by design.
CHECKS = (
    (
        "broken",
        "Broken links",
        """select mt.file_path || ' -> ' || li.source_to_target_link
        from linkage li join md_tracker mt on mt.unique_id = li.source_id
        where li.is_backlink = 0 and li.status = 'Broken' order by 1""",
    ),
    (
        "orphans",
        "Pages with no links in or out",
        """select file_path from md_tracker mt
        where links_nbr = 0 and unique_id <> :mind_map and not exists (
            select 1 from linkage li where li.target_id = mt.unique_id
            and li.is_backlink = 0 and li.source_id <> mt.unique_id)
        order by 1""",
    ),
    (
        "case_tags",
        "Tags that differ only by case",
        """select lower(tag) || ': ' || group_concat(tag, ', ') from (
            select distinct tag from page_tag order by tag)
        group by lower(tag) having count(*) > 1 order by 1""",
    ),
    (
        "untyped",
        "Untyped pages",
        """select file_path from md_tracker
        where type is null and unique_id <> :mind_map order by 1""",
    ),
)


class ReportError(ValueError):
    """The report can't be made (no database)."""


Section = tuple[str, str, list[str]]  # (key, title, items)


def report(db_path: str) -> list[Section]:
    """[(check key, check title, [items]), ...] for every check."""
    if not Path(db_path).is_file():
        raise ReportError(
            f"database {db_path} not found: run markdown_linker first"
        )
    conn = connect_read_only(db_path)
    try:
        return [
            (
                key,
                title,
                [
                    row[0]
                    for row in conn.execute(sql, {"mind_map": MIND_MAP_ID})
                ],
            )
            for key, title, sql in CHECKS
        ]
    finally:
        conn.close()


def render(sections: list[Section]) -> str:
    lines = []
    for _, title, items in sections:
        lines.append(f"{title}: {len(items)}")
        lines += [f"  {item}" for item in items]
    return "\n".join(lines)


def as_json(sections: list[Section]) -> str:
    return json.dumps({key: items for key, _, items in sections})


def failing(sections: list[Section], keys: set[str]) -> list[str]:
    """The keys in ``keys`` whose check found something."""
    return [key for key, _, items in sections if key in keys and items]
