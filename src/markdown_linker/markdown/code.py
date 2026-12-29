"""Blank out code so link and heading searches ignore it.

Masking replaces every character inside code with a space but keeps newlines,
so offsets into the masked text are valid offsets into the original.
"""

from __future__ import annotations

import re

# A backtick fence cannot have another backtick in its info string.
# A line starting with a complete code span must not hide the rest of the page.
_FENCE_OPEN = re.compile(r"^ {0,3}(`{3,}(?=[^`]*$)|~{3,})")
_FENCE_CLOSE = re.compile(r"^ {0,3}(`{3,}|~{3,})[ \t]*\r?\n?$")
_INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
_NOT_NEWLINE = re.compile(r"[^\r\n]")


def _fenced_spans(text: str) -> list[tuple[int, int]]:
    """(start, end) offsets of fenced code blocks; an unclosed fence runs to
    the end of the text."""
    spans: list[tuple[int, int]] = []
    start, fence, pos = None, "", 0
    for line in text.splitlines(keepends=True):
        if start is None:
            opened = _FENCE_OPEN.match(line)
            if opened:
                start, fence = pos, opened.group(1)
        else:
            closed = _FENCE_CLOSE.match(line)
            if closed and _closes(closed.group(1), fence):
                spans.append((start, pos + len(line)))
                start = None
        pos += len(line)
    if start is not None:
        spans.append((start, len(text)))
    return spans


def _closes(candidate: str, fence: str) -> bool:
    return candidate[0] == fence[0] and len(candidate) >= len(fence)


def _blank(text: str, spans: list[tuple[int, int]]) -> str:
    pieces, last = [], 0
    for start, end in spans:
        pieces.append(text[last:start])
        pieces.append(_NOT_NEWLINE.sub(" ", text[start:end]))
        last = end
    pieces.append(text[last:])
    return "".join(pieces)


def mask_code(text: str, inline: bool = True) -> str:
    """Return ``text`` with fenced (and optionally inline) code blanked."""
    masked = _blank(text, _fenced_spans(text))
    if not inline:
        return masked
    return _blank(masked, [m.span() for m in _INLINE_CODE.finditer(masked)])
