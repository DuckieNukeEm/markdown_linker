"""Table definitions for the markdown_linker database."""

from __future__ import annotations

from types import MappingProxyType

CREATE_STATEMENTS = (
    """
    create table if not exists md_tracker (
        unique_id         varchar(32) primary key,
        file_path         varchar(512) not null,
        title             varchar(128),
        creation_datetime text,
        update_datetime   text,
        tags              varchar(256),
        type              varchar(32),
        edit_date         text,
        links_nbr         integer not null default 0,
        backlinks_nbr     integer not null default 0
    )
    """,
    "create index if not exists md_tracker_file_path on md_tracker(file_path)",
    # linkage: one row per link written in a file. RULE: source_id is always
    # the page whose file holds the link text; target_id is the page the link
    # points at (looked up from source_to_target_link). Example, /a.md (id A)
    # contains [B](/b.md) and so /b.md (id B) lists A under "# Backlinks":
    #   link row:     source_id=A  source_to_target_link=/b.md  target_id=B
    #                 is_backlink=0
    #   backlink row: source_id=B  source_to_target_link=/a.md  target_id=A
    #                 is_backlink=1   (B's file holds the "- [Alpha](/a.md)")
    # can_backlink marks link rows whose target may receive a backlink.
    # context (link rows): the line holding the link, as plain text.
    """
    create table if not exists linkage (
        source_id             varchar(32) not null,
        source_to_target_link varchar(512) not null,
        target_id             varchar(32),
        status                varchar(32),
        is_backlink           boolean not null default 0,
        can_backlink          boolean not null default 0,
        update_datetime       text,
        context               text,
        unique (source_id, source_to_target_link, is_backlink)
    )
    """,
    "create index if not exists linkage_target_id on linkage(target_id)",
    """
    create table if not exists config (
        key   text primary key,
        value text
    )
    """,
    """
    create table if not exists page_tag (
        page_id varchar(32)  not null,
        tag     varchar(128) not null,
        primary key (page_id, tag)
    )
    """,
    "create index if not exists page_tag_tag on page_tag(tag)",
)

# Columns added after a table first shipped: (table, column, type). Older
# databases get them via ``alter table`` when opened.
# edit_date is the page's front-matter ``date`` (Wiki.js: last saved).
MIGRATIONS = (
    ("md_tracker", "type", "varchar(32)"),
    ("md_tracker", "edit_date", "text"),
    ("linkage", "context", "text"),
)

# Row migrations: the mind map page's id from before the package rename
# (mind_map.MIND_MAP_ID; not imported, mind_map imports sql). Re-running is a
# no-op.
ID_MIGRATIONS = tuple(
    f"update {table} set {column} = 'markdown_linker-mind-map'"
    f" where {column} = 'backlinks-mind-map'"
    for table, column in (
        ("md_tracker", "unique_id"),
        ("linkage", "source_id"),
        ("linkage", "target_id"),
        ("page_tag", "page_id"),
    )
)

# Views are dropped and recreated on every connect, after MIGRATIONS, so they
# always match this code.
VIEW_STATEMENTS = (
    "drop view if exists mind_map",
    # Mind map edges: page -> linked page ('linked') and page -> tag ('tag';
    # tags are nodes). Links to untracked pages drop out: source_id <> NULL
    # is not true, so the left join on t keeps no NULL targets.
    """
    create view mind_map as
    select li.source_id,
            s.title as source_title,
             s.type as source_type,
             s.file_path as source_path,
             s.tags as source_tags,
           li.target_id as target,
             t.title as target_title,
           t.type as target_type,
           t.file_path as target_path,
           t.tags as target_tags,
           'linked' as link_type
    from
        linkage li
        left join
            md_tracker s
            on s.unique_id = li.source_id
        left join
            md_tracker t
            on t.unique_id = li.target_id
    where
        li.is_backlink = 0
        and li.source_id <> li.target_id
    union all
    select
        pt.page_id as source_id,
        s.title as source_title,
        s.type as source_type,
        s.file_path as source_path,
        s.tags as source_tags,
        pt.tag as target,
        null as target_title,
        null as target_type,
        null as target_path,
        null as target_tags,
        'tag' as link_type
    from
        page_tag pt
        left join
            md_tracker s
            on s.unique_id = pt.page_id
    """,
)

# Column whitelist per table; used to validate identifiers in generic queries.
COLUMNS = MappingProxyType(
    {
        "md_tracker": (
            "unique_id",
            "file_path",
            "title",
            "creation_datetime",
            "update_datetime",
            "tags",
            "type",
            "edit_date",
            "links_nbr",
            "backlinks_nbr",
        ),
        "linkage": (
            "source_id",
            "source_to_target_link",
            "target_id",
            "status",
            "is_backlink",
            "can_backlink",
            "update_datetime",
            "context",
        ),
        "config": ("key", "value"),
        "page_tag": ("page_id", "tag"),
    }
)

# Columns that identify a row (primary key / unique constraint) per table.
KEYS = MappingProxyType(
    {
        "md_tracker": ("unique_id",),
        "linkage": ("source_id", "source_to_target_link", "is_backlink"),
        "config": ("key",),
        "page_tag": ("page_id", "tag"),
    }
)
