"""Pages with no ``type:``: ask for one, apply a default, or fail.

Runs right after the pages are opened and before anything is written, so a
failure (or quitting the prompt) leaves pages and the database unchanged.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Iterable, Sequence
from typing import Optional, TextIO

from markdown_linker.markdown import Page

# ask(page, n, total, page_types) -> a type, or None to skip this page.
Ask = Callable[[Page, int, int, Sequence[str]], Optional[str]]


class MissingTypeError(RuntimeError):
    """Pages are missing a type and the run stopped before any change."""

    def __init__(
        self,
        paths: Iterable[str],
        page_types: Sequence[str],
        stopped: bool = False,
    ) -> None:
        self.paths = tuple(paths)
        self.page_types = tuple(page_types)
        self.stopped = stopped
        super().__init__(str(self))

    def __str__(self) -> str:
        count = len(self.paths)
        if self.stopped:
            return (
                "run stopped at your request, nothing was changed "
                f"({count} page(s) still have no type)"
            )
        listed = "".join(f"\n  {path}" for path in self.paths)
        return (
            f"run stopped, nothing was changed: {count} page(s) have no type "
            f"and there is no terminal to ask for one:{listed}\n"
            f'Fix: add "type: <one of {", ".join(self.page_types)}>" to each '
            "page, or run with --default-type TYPE or --no-type-check "
            "(or set DEFAULT_TYPE, or TYPE_CHECK: false, in .markdown_linker)."
        )


class _Stop(Exception):
    """The user quit the prompt."""


def untyped(pages: Iterable[Page]) -> list[Page]:
    """Pages with no (or an empty) type. Locked pages are never written, so
    they are left out; a type not in PAGE_TYPES is not "missing"."""
    return [p for p in pages if not p.locked and p.page_type is None]


def _read_tty(prompt: str) -> str:
    sys.stderr.write(prompt)  # stderr: keeps stdout clean for reports
    sys.stderr.flush()
    return input()


def _choice(reply: str, page_types: Sequence[str]) -> Optional[str]:
    """The type named or numbered by ``reply``; None if it is neither."""
    if reply.isdigit() and 1 <= int(reply) <= len(page_types):
        return page_types[int(reply) - 1]
    return reply if reply in page_types else None


def prompt_type(
    page: Page,
    n: int,
    total: int,
    page_types: Sequence[str],
    read: Optional[Callable[[str], str]] = None,
    err: Optional[TextIO] = None,
) -> Optional[str]:
    """Ask for ``page``'s type: a type, or None when Enter skips the page.

    Raises _Stop on q, end of input (Ctrl-D) or Ctrl-C.
    """
    read = read or _read_tty
    err = err or sys.stderr
    title = page.front_matter.get("title") or page.rel_path
    choices = "  ".join(f"{i} {t}" for i, t in enumerate(page_types, 1))
    err.write(f'[{n}/{total}] {page.rel_path}  "{title}" has no type\n')
    err.write(f"  {choices}\n")
    while True:
        try:
            reply = read(
                "Type (number or name; Enter = skip this page; "
                "q = quit, nothing saved): "
            )
        except (EOFError, KeyboardInterrupt) as exc:
            raise _Stop from exc
        reply = reply.strip().lower()
        if not reply:
            return None
        if reply == "q":
            raise _Stop
        chosen = _choice(reply, page_types)
        if chosen:
            return chosen
        err.write(f"  not a type: {reply}\n")


def assign_types(
    pages: Iterable[Page],
    page_types: Sequence[str],
    *,
    default: Optional[str] = None,
    check: bool = True,
    ask: Optional[Ask] = None,
) -> list[Page]:
    """Give untyped pages a type; return the ones still untyped (skipped).

    Order: ``default`` (every untyped page gets it), then, only with
    ``check``, ``ask`` (prompt per page) or, with no ``ask``, raise
    MissingTypeError listing the pages. Without ``check`` they stay untyped.
    """
    missing = untyped(pages)
    if not missing:
        return []
    if default:
        for page in missing:
            page.set_type(default)
        return []
    if not check:
        return missing
    if ask is None:
        raise MissingTypeError([p.rel_path for p in missing], page_types)
    skipped: list[Page] = []
    for n, page in enumerate(missing, 1):
        try:
            chosen = ask(page, n, len(missing), page_types)
        except _Stop:
            still = skipped + missing[n - 1 :]
            raise MissingTypeError(
                [p.rel_path for p in still], page_types, stopped=True
            ) from None
        if chosen:
            page.set_type(chosen)
        else:
            skipped.append(page)
    return skipped
