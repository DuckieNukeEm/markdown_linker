"""Table definitions for the backlinks database."""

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
        links_nbr         integer not null default 0,
        backlinks_nbr     integer not null default 0
    )
    """,
    "create index if not exists md_tracker_file_path on md_tracker(file_path)",
    """
    create table if not exists linkage (
        source_id             varchar(32) not null,
        source_to_target_link varchar(512) not null,
        target_id             varchar(32),
        status                varchar(32),
        is_backlink           boolean not null default 0,
        can_backlink          boolean not null default 0,
        update_datetime       text,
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
    # Mind map edges: page -> linked page, and page -> tag (tags are nodes).
    """
    create view if not exists mind_map as
    select source_id, target_id as target, 'page' as target_kind
    from linkage
    where is_backlink = 0 and target_id is not null and source_id <> target_id
    union all
    select page_id, tag, 'tag' from page_tag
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
