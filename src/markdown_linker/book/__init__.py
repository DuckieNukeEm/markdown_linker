"""The collection of pages open during a run."""

from markdown_linker.book.book import (
    Book,
    DuplicateIdError,
    check_unique_ids,
)

__all__ = ["Book", "DuplicateIdError", "check_unique_ids"]
