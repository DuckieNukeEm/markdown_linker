"""Cross-linking: build, check and clean up links and backlinks."""

from markdown_linker.sync.cleanup import (
    remove_links_of_deleted_pages,
    remove_md,
    validate_book,
)
from markdown_linker.sync.sync_links import (
    DEFAULT_BACKLINK_FILE_TYPES,
    SyncPlan,
    plan_sync,
    sync_links,
)

__all__ = [
    "DEFAULT_BACKLINK_FILE_TYPES",
    "SyncPlan",
    "plan_sync",
    "remove_md",
    "remove_links_of_deleted_pages",
    "validate_book",
    "sync_links",
]
