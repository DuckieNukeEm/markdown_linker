"""Page-level queries on top of SQLite. Nothing here commits implicitly."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from markdown_linker.sql.sqlite import Row, SQLite, placeholders

# For the pages in {ids}: their link rows, plus the backlink rows that list
# them elsewhere (see the linkage comment in schema.py). In A -> B terms:
#   link row:     unique_id=A, file_path=A's path,  source_id=A
#   backlink row: unique_id=A (the linking page), file_path=B's path (the
#                 page whose backlinks section lists A), source_id=B
WEAVE_QUERY = """
select mt.unique_id, mt.file_path, li.*
from md_tracker mt
join linkage li on mt.unique_id = li.source_id and li.is_backlink = 0
where mt.unique_id in ({ids})
union all
select mt.unique_id, src.file_path, li.*
from md_tracker mt
join linkage li on mt.unique_id = li.target_id and li.is_backlink = 1
join md_tracker src on li.source_id = src.unique_id
where mt.unique_id in ({ids})
"""

# Everything a deleted file owns (its links and its own backlinks section),
# plus backlinks in other pages that point at it.
STRAND_QUERY = """
select mt.unique_id, mt.file_path, li.*
from md_tracker mt
join linkage li on mt.unique_id = li.source_id
where mt.file_path in ({paths})
union all
select mt.unique_id, mt.file_path, li.*
from md_tracker mt
join linkage li on mt.unique_id = li.source_id and li.is_backlink = 1
where li.source_to_target_link in ({paths})
"""

UPSERT_MD = """
insert into md_tracker
    (unique_id, file_path, title, creation_datetime, update_datetime, tags, type,
     edit_date)
values (?, ?, ?, coalesce(?, ?), ?, ?, ?, ?)
on conflict (unique_id) do update set
    file_path = excluded.file_path,
    title = excluded.title,
    tags = excluded.tags,
    type = excluded.type,
    edit_date = excluded.edit_date,
    update_datetime = excluded.update_datetime,
    creation_datetime = coalesce(?, md_tracker.creation_datetime)
"""

UPSERT_LINK = """
insert into linkage (source_id, source_to_target_link, target_id, status,
                     is_backlink, can_backlink, update_datetime, context)
values (?, ?, (select unique_id from md_tracker where file_path = ?), ?, ?, ?, ?,
        ?)
on conflict (source_id, source_to_target_link, is_backlink) do update set
    target_id = excluded.target_id,
    status = excluded.status,
    can_backlink = excluded.can_backlink,
    update_datetime = excluded.update_datetime,
    context = excluded.context
"""

# The pages that link to page ``target_id``: {path: (type, context)}.
LINKED_FROM = """
select s.file_path, s.type, li.context
from linkage li
join md_tracker s on s.unique_id = li.source_id
where li.target_id = ? and li.is_backlink = 0
order by li.source_to_target_link
"""

TAGGED = """
select pt.tag, mt.file_path, mt.title
from page_tag pt
join md_tracker mt on mt.unique_id = pt.page_id
"""

DELETE_LINK = """
delete from linkage
where source_id = ? and source_to_target_link = ? and is_backlink = ?
"""

ADD_COUNTS = """
update md_tracker set
    links_nbr = (select count(*) from linkage
                 where source_id = md_tracker.unique_id and is_backlink = 0),
    backlinks_nbr = (select count(*) from linkage
                     where source_id = md_tracker.unique_id and is_backlink = 1)
where unique_id in ({ids})
"""

PULL_LINKS = """
select li.source_id as page_id, li.source_to_target_link as path, mt.title
from linkage li left join md_tracker mt on mt.unique_id = li.target_id
where li.is_backlink = 0 and li.source_id in ({ids})
order by li.rowid
"""

PULL_BACKLINKS = """
select li.target_id as page_id, src.file_path as path, src.title
from linkage li join md_tracker src on src.unique_id = li.source_id
where li.is_backlink = 1 and li.target_id in ({ids})
order by li.rowid
"""


LAST_UPDATE = "LAST_UPDATE"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _file_part(link: str) -> str:
    return link.split("#", 1)[0].split("?", 1)[0]


def _group(rows: list[Row]) -> dict[str, dict[str, Optional[str]]]:
    grouped: dict[str, dict[str, Optional[str]]] = {}
    for row in rows:
        grouped.setdefault(row["page_id"], {})[row["path"]] = row["title"]
    return grouped


@dataclass
class PageDB:
    """Queries the rest of the package uses; call ``commit()`` to persist."""

    db: SQLite

    def _in(self, query: str, values: Sequence[str], name: str) -> list[Row]:
        if not values:
            return []
        marks = placeholders(len(values))
        params = list(values) * query.count("{" + name + "}")
        return self.db.sql(query.format(**{name: marks}), params)

    def pull_md(self, keys: Optional[Sequence[str]] = None) -> list[Row]:
        """md_tracker rows matching unique ids or file paths; all if empty."""
        if not keys:
            return self.db.read("md_tracker")
        marks = placeholders(len(keys))
        return self.db.sql(
            f"select * from md_tracker where unique_id in ({marks}) "
            f"or file_path in ({marks}) order by rowid",
            [*keys, *keys],
        )

    def update_md(
        self,
        markdown_id: str,
        relative_filepath: str,
        title: Optional[str],
        creation_date: Optional[str],
        tags: Sequence[str],
        page_type: Optional[str] = None,
        edit_date: Optional[str] = None,
    ) -> None:
        """Create or update a page's md_tracker row and its page_tag rows,
        then refresh counts.

        ``creation_date`` comes from the YAML; if absent the existing value
        is kept, or now is used for a new row. ``edit_date`` is the YAML
        ``date`` (when the page was last saved), stored as written.
        """
        now = _now()
        created = None if creation_date in (None, "") else str(creation_date)
        tag_text = ", ".join(tags) or None
        self.db.sql(
            UPSERT_MD,
            [markdown_id, relative_filepath, title, created, now, now]
            + [tag_text, page_type, edit_date, created],
        )
        self.db.delete("page_tag", "page_id", markdown_id)
        for tag in tags:
            self.db.write("page_tag", {"page_id": markdown_id, "tag": tag})
        self.add_counts([markdown_id])

    def pull_tags(self, unique_id: str) -> list[str]:
        rows = self.db.sql(
            "select tag from page_tag where page_id = ? order by rowid",
            [unique_id],
        )
        return [row["tag"] for row in rows]

    def pull_mind_map(self) -> list[Row]:
        """Edges: source_id -> target (a page id or a tag), link_type."""
        return self.db.sql("select * from mind_map")

    def add_counts(self, unique_ids: Sequence[str]) -> None:
        self._in(ADD_COUNTS, unique_ids, "ids")

    def delete_md(self, relative_path: str) -> None:
        self.db.sql(
            "delete from page_tag where page_id in"
            " (select unique_id from md_tracker where file_path = ?)",
            [relative_path],
        )
        self.db.delete("md_tracker", "file_path", relative_path)

    def update_links(
        self,
        source_id: str,
        source_to_target_link: str,
        *,
        is_backlink: bool,
        can_backlink: bool = False,
        status: str = "",
        delete: bool = False,
        context: Optional[str] = None,
    ) -> None:
        """Create/update one linkage row, or delete it when ``delete``.

        ``source_id`` is the page whose file holds the link text: the linking
        page for a link row, the listing page for a backlink row
        (``is_backlink=True``). target_id is resolved from md_tracker by the
        link's file path. See the linkage comment in schema.py.
        """
        key = [source_id, source_to_target_link, int(is_backlink)]
        if delete:
            self.db.sql(DELETE_LINK, key)
            return
        self.db.sql(
            UPSERT_LINK,
            [
                source_id,
                source_to_target_link,
                _file_part(source_to_target_link),
            ]
            + [status, int(is_backlink), int(can_backlink), _now(), context],
        )

    def linked_from(
        self, target_id: str
    ) -> dict[str, tuple[Optional[str], Optional[str]]]:
        """{path of a page linking to ``target_id``: (its type, the context
        of its first link)}."""
        found: dict[str, tuple[Optional[str], Optional[str]]] = {}
        for row in self.db.sql(LINKED_FROM, [target_id]):
            path, page_type, context = (
                row["file_path"],
                row["type"],
                row["context"],
            )
            if path not in found or not found[path][1]:
                found[path] = (page_type, context)
        return found

    def pull_tagged(self) -> list[Row]:
        """(tag, file_path, title) for every tag on every tracked page."""
        return self.db.sql(TAGGED)

    def delete_backlinks(self, source_id: str) -> None:
        """Delete every backlink row held by page ``source_id``."""
        self.db.sql(
            "delete from linkage where source_id = ? and is_backlink = 1",
            [source_id],
        )

    def pull_links(
        self, unique_ids: Sequence[str]
    ) -> dict[str, dict[str, Optional[str]]]:
        """{page id: {target path: target title}} for regular links."""
        return _group(self._in(PULL_LINKS, unique_ids, "ids"))

    def pull_backlinks(
        self, unique_ids: Sequence[str]
    ) -> dict[str, dict[str, Optional[str]]]:
        """{page id: {source path: source title}} for backlinks to the page."""
        return _group(self._in(PULL_BACKLINKS, unique_ids, "ids"))

    def pull_sync_rows(self, unique_ids: Sequence[str]) -> list[Row]:
        return self._in(WEAVE_QUERY, unique_ids, "ids")

    def pull_deleted_page_rows(
        self, relative_paths: Sequence[str]
    ) -> list[Row]:
        return self._in(STRAND_QUERY, relative_paths, "paths")

    def stamp_last_update(self) -> None:
        """Record now (to the microsecond) as LAST_UPDATE in config.

        Call after pages are written, so their files are not newer.
        """
        self.save_config({LAST_UPDATE: datetime.now(timezone.utc).isoformat()})

    def last_update(self) -> Optional[datetime]:
        """LAST_UPDATE from config; for databases written before it existed,
        the newest update_datetime across md_tracker and linkage."""
        stamp = self.load_config().get(LAST_UPDATE)
        if stamp:
            return datetime.fromisoformat(stamp)
        (row,) = self.db.sql(
            "select max(stamp) as stamp from ("
            " select max(update_datetime) as stamp from md_tracker"
            " union all select max(update_datetime) from linkage)"
        )
        return datetime.fromisoformat(row["stamp"]) if row["stamp"] else None

    def save_config(self, values: Mapping[str, Any]) -> None:
        """Store each value as JSON under its key, replacing older values."""
        for key, value in values.items():
            self.db.update("config", {"key": key, "value": json.dumps(value)})

    def load_config(self) -> dict[str, Any]:
        """The config table with values decoded from JSON."""
        return {k: json.loads(v) for k, v in self.db.read_config().items()}

    def delete_config(self, keys: Sequence[str]) -> list[str]:
        """Delete ``keys`` from config; return the ones that existed."""
        existing = self.db.read_config()
        removed = [key for key in keys if key in existing]
        for key in removed:
            self.db.delete("config", "key", key)
        return removed

    def commit(self) -> None:
        self.db.commit()
