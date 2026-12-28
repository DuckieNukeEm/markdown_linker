"""Tests for markdown_linker.utils.paths."""

from pathlib import Path

import pytest

from markdown_linker.utils import (
    BROKEN,
    OTHER,
    VALID,
    check_if_exists,
    format_abs_path,
    format_rel_path,
    list_files,
)
from markdown_linker.utils.paths import wanted_suffixes, wants_html


@pytest.fixture
def wiki(tmp_path: Path) -> Path:
    """A small wiki tree rooted at tmp_path."""
    (tmp_path / "not").mkdir()
    (tmp_path / "not" / "ted.md").write_text("ted")
    (tmp_path / "universe.md").write_text("universe")
    (tmp_path / "page.html").write_text("<p>html</p>")
    (tmp_path / "image.png").write_bytes(b"\x89PNG")
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "HEAD.md").write_text("not wiki content")
    return tmp_path


# ---------------------------------------------------------------------------
# format_rel_path
# ---------------------------------------------------------------------------


def test_format_rel_path_strips_root_from_absolute_path(wiki: Path) -> None:
    assert format_rel_path(str(wiki / "not" / "ted.md"), wiki) == "/not/ted.md"


def test_format_rel_path_accepts_root_with_trailing_slash(wiki: Path) -> None:
    root = str(wiki) + "/"
    assert format_rel_path(str(wiki / "universe.md"), root) == "/universe.md"


def test_format_rel_path_keeps_wiki_root_path_unchanged(wiki: Path) -> None:
    assert format_rel_path("/not/ted.md", wiki) == "/not/ted.md"


def test_format_rel_path_adds_leading_slash_to_bare_relative(
    wiki: Path,
) -> None:
    assert format_rel_path("not/ted.md", wiki) == "/not/ted.md"


def test_format_rel_path_normalises_dot_segments(wiki: Path) -> None:
    assert format_rel_path("/not/../universe.md", wiki) == "/universe.md"


# ---------------------------------------------------------------------------
# format_abs_path
# ---------------------------------------------------------------------------


def test_format_abs_path_joins_wiki_root_path_onto_root(wiki: Path) -> None:
    assert format_abs_path("/not/ted.md", wiki) == str(wiki / "not" / "ted.md")


def test_format_abs_path_handles_trailing_slash_on_root(wiki: Path) -> None:
    root = str(wiki) + "/"
    assert format_abs_path("/not/ted.md", root) == str(wiki / "not" / "ted.md")


def test_format_abs_path_handles_bare_relative(wiki: Path) -> None:
    assert format_abs_path("not/ted.md", wiki) == str(wiki / "not" / "ted.md")


def test_format_abs_path_round_trips_with_format_rel_path(wiki: Path) -> None:
    rel = "/not/ted.md"
    assert format_rel_path(format_abs_path(rel, wiki), wiki) == rel


# ---------------------------------------------------------------------------
# check_if_exists
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("link", "expected"),
    [
        ("http://example.com", "http"),
        ("https://example.com/a.md", "https"),
        ("s3://bucket/key.md", "s3"),
        ("mailto:bob@example.com", "mailto"),
    ],
)
def test_check_if_exists_returns_scheme_for_internet_links(
    wiki: Path, link: str, expected: str
) -> None:
    assert check_if_exists(link, wiki) == (expected, link)


def test_check_if_exists_valid_for_existing_file(wiki: Path) -> None:
    assert check_if_exists("/not/ted.md", wiki) == (VALID, "/not/ted.md")


def test_check_if_exists_broken_for_missing_file(wiki: Path) -> None:
    assert check_if_exists("/gone.md", wiki) == (BROKEN, "/gone.md")


def test_check_if_exists_ignores_anchor_when_checking(wiki: Path) -> None:
    link = "/not/ted.md#section"
    assert check_if_exists(link, wiki) == (VALID, link)


def test_check_if_exists_broken_for_directory(wiki: Path) -> None:
    assert check_if_exists("/not", wiki) == (BROKEN, "/not")


@pytest.mark.parametrize("link", ["", "#just-an-anchor"])
def test_check_if_exists_other_for_non_paths(wiki: Path, link: str) -> None:
    assert check_if_exists(link, wiki) == (OTHER, link)


# ---------------------------------------------------------------------------
# list_files
# ---------------------------------------------------------------------------


def test_list_files_returns_all_files_by_default(wiki: Path) -> None:
    result = list_files(wiki, wiki)
    assert result == sorted(
        str(wiki / name)
        for name in ("image.png", "not/ted.md", "page.html", "universe.md")
    )


def test_list_files_markdown_only(wiki: Path) -> None:
    result = list_files(wiki, wiki, is_markdown=True)
    assert result == [str(wiki / "not" / "ted.md"), str(wiki / "universe.md")]


def test_list_files_html_only(wiki: Path) -> None:
    assert list_files(wiki, wiki, is_html=True) == [str(wiki / "page.html")]


def test_list_files_markdown_and_html(wiki: Path) -> None:
    result = list_files(wiki, wiki, is_markdown=True, is_html=True)
    assert result == [
        str(wiki / "not" / "ted.md"),
        str(wiki / "page.html"),
        str(wiki / "universe.md"),
    ]


def test_list_files_accepts_wiki_root_relative_directory(wiki: Path) -> None:
    result = list_files("/not", wiki, is_markdown=True)
    assert result == [str(wiki / "not" / "ted.md")]


def test_list_files_skips_hidden_directories(wiki: Path) -> None:
    result = list_files(wiki, wiki, is_markdown=True)
    assert str(wiki / ".git" / "HEAD.md") not in result


def test_wants_html() -> None:
    assert wants_html([".md", ".HTML"]) is True
    assert wants_html([".htm"]) is True
    assert wants_html([".md"]) is False


def test_wanted_suffixes() -> None:
    assert wanted_suffixes(True, False) == {".md"}
    assert wanted_suffixes(True, True) == {".md", ".html", ".htm"}
    assert wanted_suffixes(False, False) is None
