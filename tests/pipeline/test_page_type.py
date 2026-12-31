"""Missing page types: prompting, defaults, and failing without a terminal."""

from pathlib import Path

import pytest

from markdown_linker.markdown import Page
from markdown_linker.pipeline.page_type import (
    MissingTypeError,
    assign_types,
    prompt_type,
    untyped,
)

TYPES = ("note", "quote", "book")


def make(root: Path, rel: str, extra: str = "", lock: str = "false") -> Page:
    path = root / rel.lstrip("/")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"---\nid: {path.stem}\ntitle: {path.stem.title()}\n{extra}"
        f"backlink: true\nlock: {lock}\n---\nBody\n",
        encoding="utf-8",
    )
    return Page.load(rel, root)


def answers(*replies: str):
    """A fake ``read`` that returns ``replies`` in order and records prompts."""
    queue = list(replies)
    prompts = []

    def read(prompt: str) -> str:
        prompts.append(prompt)
        reply = queue.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply

    read.prompts = prompts
    return read


# ---------------------------------------------------------------------------
# untyped
# ---------------------------------------------------------------------------


def test_untyped_skips_typed_locked_and_unknown(tmp_path: Path) -> None:
    pages = [
        make(tmp_path, "/plain.md"),
        make(tmp_path, "/empty.md", "type: ''\n"),
        make(tmp_path, "/typed.md", "type: note\n"),
        make(tmp_path, "/odd.md", "type: essay\n"),  # unknown, not missing
        make(tmp_path, "/locked.md", lock="true"),
    ]
    assert [p.rel_path for p in untyped(pages)] == ["/plain.md", "/empty.md"]


# ---------------------------------------------------------------------------
# prompt_type
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "reply, expected", [("2", "quote"), (" Book ", "book")]
)
def test_prompt_accepts_number_or_name(
    tmp_path: Path, reply: str, expected: str
) -> None:
    page = make(tmp_path, "/a.md")
    assert prompt_type(page, 1, 1, TYPES, read=answers(reply)) == expected


def test_prompt_shows_page_and_choices_on_stderr(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    prompt_type(make(tmp_path, "/a.md"), 3, 24, TYPES, read=answers("1"))
    captured = capsys.readouterr()
    assert captured.out == ""
    assert '[3/24] /a.md  "A" has no type' in captured.err
    assert "1 note  2 quote  3 book" in captured.err


def test_prompt_reasks_on_invalid_input(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    read = answers("9", "essay", "note")
    assert (
        prompt_type(make(tmp_path, "/a.md"), 1, 1, TYPES, read=read) == "note"
    )
    assert len(read.prompts) == 3
    assert "not a type: essay" in capsys.readouterr().err


def test_prompt_enter_skips(tmp_path: Path) -> None:
    assert (
        prompt_type(make(tmp_path, "/a.md"), 1, 1, TYPES, read=answers(""))
        is None
    )


@pytest.mark.parametrize("reply", ["q", EOFError(), KeyboardInterrupt()])
def test_prompt_quit_stops(tmp_path: Path, reply) -> None:
    with pytest.raises(MissingTypeError):
        assign_types(
            [make(tmp_path, "/a.md")],
            TYPES,
            ask=lambda p, n, total, types: prompt_type(
                p, n, total, types, read=answers(reply)
            ),
        )


# ---------------------------------------------------------------------------
# assign_types
# ---------------------------------------------------------------------------


def test_check_off_leaves_pages_alone(tmp_path: Path) -> None:
    page = make(tmp_path, "/a.md")
    assert assign_types([page], TYPES, check=False) == [page]
    assert page.page_type is None and not page.need_update


def test_default_sets_every_untyped_page(tmp_path: Path) -> None:
    pages = [make(tmp_path, "/a.md"), make(tmp_path, "/b.md", "type: book\n")]
    assert assign_types(pages, TYPES, default="quote") == []
    assert [p.page_type for p in pages] == ["quote", "book"]
    assert pages[0].need_update and not pages[1].need_update


def test_ask_is_called_per_page_and_skips_are_kept(tmp_path: Path) -> None:
    pages = [make(tmp_path, "/a.md"), make(tmp_path, "/b.md")]
    calls = []

    def ask(page, n, total, types):
        calls.append((page.rel_path, n, total))
        return "note" if page.rel_path == "/a.md" else None

    skipped = assign_types(pages, TYPES, ask=ask)
    assert calls == [("/a.md", 1, 2), ("/b.md", 2, 2)]
    assert [p.rel_path for p in skipped] == ["/b.md"]
    assert pages[0].page_type == "note" and pages[1].page_type is None


def test_no_terminal_fails_listing_every_page(tmp_path: Path) -> None:
    pages = [make(tmp_path, "/a.md"), make(tmp_path, "/b.md")]
    with pytest.raises(MissingTypeError) as caught:
        assign_types(pages, TYPES, ask=None)
    message = str(caught.value)
    assert message.startswith(
        "run stopped, nothing was changed: 2 page(s) have no type"
    )
    assert "\n  /a.md\n  /b.md\n" in message
    assert 'Fix: add "type: <one of note, quote, book>" to each page' in message
    assert "--default-type TYPE or --no-type-check" in message
    assert caught.value.paths == ("/a.md", "/b.md")
    assert all(p.page_type is None for p in pages)


def test_quit_message_counts_pages_still_untyped(tmp_path: Path) -> None:
    pages = [make(tmp_path, f"/{c}.md") for c in "abc"]
    replies = iter(["note", "q"])

    def ask(page, n, total, types):
        return prompt_type(page, n, total, types, read=lambda _: next(replies))

    with pytest.raises(MissingTypeError) as caught:
        assign_types(pages, TYPES, ask=ask)
    assert str(caught.value) == (
        "run stopped at your request, nothing was changed "
        "(2 page(s) still have no type)"
    )


def test_nothing_missing_never_asks(tmp_path: Path) -> None:
    page = make(tmp_path, "/a.md", "type: note\n")
    assert assign_types([page], TYPES, ask=None) == []
