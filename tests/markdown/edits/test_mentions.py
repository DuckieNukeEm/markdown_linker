"""``markdown_linker mentions [--fix] [--min-length N]``: unlinked titles."""

from pathlib import Path

import pytest
from conftest import md_page

from markdown_linker.main import cli
from markdown_linker.markdown.edits.mentions import find_mentions

A_BODY = (
    "Intro line.\n"  # line 7 (front matter is lines 1-6)
    "Our beta test of Betamax. Then Beta again.\n"
    "Talk [Gamma](/g.md) and Gamma.\n"
    "Use `Beta` in code; Big Data is long.\n"
    "```\nBeta\n```\n"
    "# Beta heading\n"
    "The ox is short.\n"
)


@pytest.fixture
def pages(site) -> Path:
    root = site()
    (root / "a.md").write_text(md_page("a", "Alpha", A_BODY))
    (root / "b.md").write_text(md_page("b", "Beta", "Beta is me.\n"))
    (root / "g.md").write_text(md_page("g", "Gamma"))
    (root / "o.md").write_text(md_page("o", "Ox"))
    (root / "bd.md").write_text(md_page("bd", "Big Data"))
    (root / "big.md").write_text(md_page("big", "Big"))
    (root / "x1.md").write_text(md_page("x1", "Twin", "Twin here.\n"))
    (root / "x2.md").write_text(md_page("x2", "twin", "A twin.\n"))
    return root


def test_finds_first_unlinked_mention_per_title(pages: Path) -> None:
    found = {
        (m.page, m.title, m.line) for m in find_mentions(pages, min_length=3)
    }
    assert found == {
        ("/a.md", "Beta", 8),  # "beta" in line 8; Betamax is not a match
        ("/a.md", "Big Data", 10),  # the longer title wins over "Big"
    }
    # not: Gamma (already linked), code, headings, Ox (too short), own
    # title, Twin/twin (two pages share it)


def test_min_length(pages: Path) -> None:
    titles = {m.title for m in find_mentions(pages, min_length=2)}
    assert "Ox" in titles


def test_cli_lists_mentions(pages: Path, capsys: pytest.CaptureFixture) -> None:
    assert cli(["mentions"]) == 0
    out = capsys.readouterr().out
    assert '/a.md: "Beta" line 8\n' in out
    assert '/a.md: "Big Data" line 10\n' in out
    assert "Ox" not in out  # default --min-length 4


def test_fix_links_first_mention_and_runs(
    pages: Path, capsys: pytest.CaptureFixture
) -> None:
    (pages / "l.md").write_text(
        md_page("l", "Locked", "Beta here.\n").replace(
            "lock: false", "lock: true"
        )
    )
    assert cli(["mentions", "--fix", "-q"]) == 0
    a = (pages / "a.md").read_text()
    assert "Our [beta](/b.md) test of Betamax. Then Beta again." in a
    assert "[Big Data](/bd.md) is long" in a
    assert "Beta here." in (pages / "l.md").read_text()
    assert "- [Alpha](/a.md)" in (pages / "b.md").read_text()  # run done
    assert "linked 2 mention(s) in 1 page(s)" in capsys.readouterr().out
    assert cli(["mentions"]) == 0  # nothing left but the locked page
    assert capsys.readouterr().out.strip() == '/l.md: "Beta" line 7'


def test_backlinks_section_is_ignored(site) -> None:
    root = site()
    (root / "b.md").write_text(md_page("b", "Beta"))
    (root / "c.md").write_text(
        md_page("c", "Gamma", "Text.\n\n# Backlinks\n\nBeta mentioned.\n")
    )
    assert find_mentions(root) == []


def test_no_titles_long_enough(site) -> None:
    root = site()
    (root / "o.md").write_text(md_page("o", "Ox", "An ox.\n"))
    assert find_mentions(root) == []


def test_cli_needs_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert cli(["mentions"]) == 1
