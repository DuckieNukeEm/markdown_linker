"""Regression tests for bugs B1-B8."""

import re
from pathlib import Path

import pytest
from conftest import md_page

from markdown_linker.book import DuplicateIdError
from markdown_linker.hook import main as hook_main
from markdown_linker.main import cli
from markdown_linker.markdown.edits.move import edit_links
from markdown_linker.markdown.edits.titles import retitle_edit
from markdown_linker.markdown.links import link_finder
from markdown_linker.markdown.page import format_link
from markdown_linker.sql import DatabaseError, SQLite
from markdown_linker.utils.paths import build_index
from mdpage.cli import main as mdpage_main
from tests.test_end_to_end import Wiki, page_text


@pytest.fixture
def bare(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Wiki:
    monkeypatch.chdir(tmp_path)
    return Wiki(tmp_path)


# B1: titles with [ or ]


def test_format_link_escapes_brackets_and_backslash() -> None:
    assert format_link("A [x]\\y", "/a.md") == r"[A \[x\]\\y](/a.md)"


def test_escaped_title_reads_back() -> None:
    line = format_link("A [draft]", "/a.md")
    assert link_finder(line) == {"/a.md": "A [draft]"}


def test_bracket_title_keeps_backlink_when_other_link_removed(
    bare: Wiki,
) -> None:
    bare.write("/a.md", page_text("a", "A [draft]", "See [B](/b.md).\n"))
    bare.write("/c.md", page_text("c", "Cee", "See [B](/b.md).\n"))
    bare.write("/b.md", page_text("b", "Beta", "Text.\n"))
    bare.run()
    bare.write("/c.md", page_text("c", "Cee", "No link.\n"))
    bare.run()
    section = bare.read("/b.md").split("# Backlinks", 1)[1]
    assert r"[A \[draft\]](/a.md)" in section
    assert "/c.md" not in section
    assert bare.run() == []


def test_validate_database_restores_hand_deleted_section(bare: Wiki) -> None:
    bare.write("/a.md", page_text("a", "Alpha", "See [B](/b.md).\n"))
    bare.write("/b.md", page_text("b", "Beta", "Text.\n"))
    bare.run()
    text = bare.read("/b.md")
    bare.write("/b.md", re.sub(r"\n# Backlinks.*", "\n", text, flags=re.S))
    assert bare.run(validate_database=True) == ["/b.md"]
    assert "- [Alpha](/a.md)" in bare.read("/b.md")


def test_retitle_escapes_new_title_in_link_text(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("x")
    text = r"See [A \[draft\]](/a.md)."
    edit = retitle_edit(text, "A [draft]", "A [final]")
    out, changed = edit_links(
        text, "/a.md", tmp_path, "/c.md", build_index(tmp_path), edit
    )
    assert out == r"See [A \[final\]](/a.md)."
    assert len(changed) == 1


# B2: duplicate ids stop move, delete and mentions before any write


def _tree(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


@pytest.fixture
def twins(site) -> Path:
    root = site()
    (root / "a.md").write_text(md_page("same", "Alpha", "See [C](/c.md).\n"))
    (root / "b.md").write_text(md_page("same", "Beta", "See [C](/c.md) C.\n"))
    (root / "c.md").write_text(md_page("c", "Cee", "Alpha here.\n"))
    return root


@pytest.mark.parametrize(
    "argv",
    [
        ["move", "/c.md", "/d.md"],
        ["delete", "/c.md", "--unlink"],
        ["mentions", "--fix", "--min-length", "3"],
    ],
)
def test_duplicate_ids_stop_page_commands_before_writing(
    twins: Path, argv: list[str], caplog: pytest.LogCaptureFixture
) -> None:
    before = _tree(twins)
    assert cli([*argv, "-q"]) == 2
    assert "duplicate page ids: same: /a.md, /b.md" in caplog.text
    assert _tree(twins) == before


def test_page_command_run_duplicate_ids_exit_2(
    site, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = site()
    (root / "a.md").write_text(md_page("a", "Alpha", "Mentions Beta.\n"))
    (root / "b.md").write_text(md_page("b", "Beta"))

    def boom(*args, **kwargs):
        raise DuplicateIdError("duplicate page ids: x")

    monkeypatch.setattr("markdown_linker.commands.page_cli.run", boom)
    assert cli(["mentions", "--fix", "-q"]) == 2


# B3: a page that isn't UTF-8 is skipped with a warning

LATIN1 = (
    b"---\nid: bad\ntitle: Bad\nbacklink: true\nlock: false\n---\ncaf\xe9\n"
)


@pytest.fixture
def latin(bare: Wiki) -> Wiki:
    bare.write("/a.md", page_text("a", "Alpha", "See [B](/b.md). Beta.\n"))
    bare.write("/b.md", page_text("b", "Beta", "Text.\n"))
    (bare.root / "bad.md").write_text(page_text("bad", "Bad", "See /a.md\n"))
    bare.run()
    (bare.root / "bad.md").write_bytes(LATIN1)
    return bare


def _bad_rows(wiki: Wiki) -> list:
    with SQLite(wiki.db) as database:
        rows = database.sql("SELECT * FROM md_tracker WHERE unique_id = 'bad'")
    return [dict(r) for r in rows]


def test_run_skips_non_utf8_page(
    latin: Wiki, caplog: pytest.LogCaptureFixture
) -> None:
    rows = _bad_rows(latin)
    latin.write("/c.md", page_text("c", "Cee", "See [B](/b.md).\n"))
    assert "/b.md" in latin.run(validate_database=True)
    assert "- [Cee](/c.md)" in latin.read("/b.md")
    assert "isn't UTF-8" in caplog.text and "/bad.md" in caplog.text
    assert (latin.root / "bad.md").read_bytes() == LATIN1
    assert _bad_rows(latin) == rows


@pytest.mark.parametrize(
    "argv",
    [["move", "/b.md", "/c.md"], ["mentions", "--fix"], ["delete", "/b.md"]],
)
def test_page_commands_skip_non_utf8_page(
    latin: Wiki, argv: list[str], caplog: pytest.LogCaptureFixture
) -> None:
    assert cli([*argv, *latin.args, "-q"]) == 0
    assert "/bad.md" in caplog.text
    assert (latin.root / "bad.md").read_bytes() == LATIN1


def test_mdpage_search_body_skips_non_utf8_page(
    latin: Wiki, capsys: pytest.CaptureFixture
) -> None:
    root = str(latin.root)
    args = ["search", root, "text", "-b", "--root", root]
    assert mdpage_main([*args, "--db", str(latin.db)]) == 0
    assert "[Beta](/b.md)" in capsys.readouterr().out


def test_mdpage_link_non_utf8_page_is_an_error(
    latin: Wiki, capsys: pytest.CaptureFixture
) -> None:
    bad = str(latin.root / "bad.md")
    assert mdpage_main(["link", bad, "--root", str(latin.root)]) == 1
    assert "mdpage: error:" in capsys.readouterr().err


# B4/B5: CRLF pages keep CRLF; reference links in them are found


def crlf(text: str) -> bytes:
    return text.replace("\n", "\r\n").encode()


A_BODY = "See [B](/b.md) and [B][r].\n\n[r]: /b.md\n\nEnd.\n"


@pytest.fixture
def crlf_wiki(bare: Wiki) -> Wiki:
    (bare.root / "a.md").write_bytes(crlf(page_text("a", "Alpha", A_BODY)))
    (bare.root / "b.md").write_bytes(crlf(page_text("b", "Beta", "B.\n")))
    (bare.root / "c.md").write_bytes(crlf(page_text("c", "Cee", "Beta!\n")))
    bare.run()
    return bare


def test_reference_link_in_crlf_page_is_found(bare: Wiki) -> None:
    body = "See [B][r].\n\n[r]: /b.md\n"
    (bare.root / "a.md").write_bytes(crlf(page_text("a", "Alpha", body)))
    bare.write("/b.md", page_text("b", "Beta", "B.\n"))
    bare.run()
    assert "- [Alpha](/a.md)" in bare.read("/b.md")


def test_move_keeps_crlf(crlf_wiki: Wiki) -> None:
    before = (crlf_wiki.root / "a.md").read_bytes()
    assert cli(["move", "/b.md", "/d.md", *crlf_wiki.args, "-q"]) == 0
    after = (crlf_wiki.root / "a.md").read_bytes()
    assert after == before.replace(b"/b.md", b"/d.md")


def test_unlink_keeps_crlf(crlf_wiki: Wiki) -> None:
    before = (crlf_wiki.root / "a.md").read_bytes()
    assert cli(["delete", "/b.md", "--unlink", *crlf_wiki.args, "-q"]) == 0
    expected = (
        before.replace(b"[B](/b.md)", b"B")
        .replace(b"[B][r]", b"B")
        .replace(b"[r]: /b.md\r\n", b"")
    )
    assert (crlf_wiki.root / "a.md").read_bytes() == expected


def test_mentions_fix_keeps_crlf(crlf_wiki: Wiki) -> None:
    before = (crlf_wiki.root / "c.md").read_bytes()
    assert cli(["mentions", "--fix", *crlf_wiki.args, "-q"]) == 0
    after = (crlf_wiki.root / "c.md").read_bytes()
    assert after == before.replace(b"Beta!", b"[Beta](/b.md)!")


# B7: database errors are one readable line, exit 1


@pytest.fixture
def junk_db(bare: Wiki) -> Wiki:
    bare.write("/a.md", page_text("a", "Alpha", "Text.\n"))
    bare.db.write_text("not a database\n" * 100)
    return bare


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["report"],
        ["config", "show"],
        ["mindmap", "-e", "json"],
        ["move", "/a.md", "/b.md"],
    ],
)
def test_non_sqlite_db_is_an_error(
    junk_db: Wiki, argv: list[str], caplog: pytest.LogCaptureFixture
) -> None:
    no_root = argv[:1] in (["report"], ["config"])
    args = junk_db.args[2:] if no_root else junk_db.args
    assert cli([*argv, *args]) == 1
    assert str(junk_db.db) in caplog.text
    assert "Traceback" not in caplog.text


def test_db_in_missing_folder_is_an_error(
    bare: Wiki, caplog: pytest.LogCaptureFixture
) -> None:
    bare.write("/a.md", page_text("a", "Alpha", "Text.\n"))
    db = bare.root.parent / "nope" / "wiki.db"
    assert cli(["--root", str(bare.root), "--db", str(db)]) == 1
    assert str(db) in caplog.text
    assert not db.parent.exists()


def test_mdpage_search_non_sqlite_db_is_an_error(
    junk_db: Wiki, capsys: pytest.CaptureFixture
) -> None:
    root = str(junk_db.root)
    argv = ["search", root, "alpha", "--root", root, "--db", str(junk_db.db)]
    assert mdpage_main(argv) == 1
    assert "mdpage: error: " in capsys.readouterr().err


def test_hook_database_error_exit_1(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom() -> int:
        raise DatabaseError("can't open database /x.db: boom")

    monkeypatch.setattr("markdown_linker.hook._hook", boom)
    assert hook_main(["-q"]) == 1


# B8: mdpage search -b skips generated tag pages


def test_mdpage_search_body_skips_tag_pages(
    site, capsys: pytest.CaptureFixture
) -> None:
    root = site("TAG_PAGES_DIR: tags\n")
    (root / "a.md").write_text(md_page("a", "Alpha", "Crumbs.\n", "tags: x\n"))
    assert cli(["-q"]) == 0
    assert (root / "tags" / "x.md").is_file()
    assert mdpage_main(["search", "alpha", "-b", "-t"]) == 0
    assert capsys.readouterr().out == "[Alpha](/a.md)\n"
