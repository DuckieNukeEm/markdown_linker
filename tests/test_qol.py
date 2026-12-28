"""Quality-of-life behaviour: config checks, --no- flags, skipped pages,
side-effect-free dry runs, the run summary, report and move."""

import hashlib
import json
import logging
from pathlib import Path

import pytest

from markdown_linker.main import RunOptions, cli, run
from markdown_linker.sql import PageDB, SQLite


def page(uid: str, title: str, body: str = "", extra: str = "") -> str:
    return (
        f"---\nid: {uid}\ntitle: {title}\ntags: t\n{extra}"
        f"backlink: true\nlock: false\n---\n{body}"
    )


@pytest.fixture
def wiki(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """tmp_path/.markdown_linker -> wiki.db, ROOT_DIR wiki; /a.md links to /b.md."""
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "wiki"
    root.mkdir()
    (root / "a.md").write_text(page("a", "Alpha", "See [Beta](/b.md).\n"))
    (root / "b.md").write_text(page("b", "Beta", "Just text.\n"))
    (tmp_path / ".markdown_linker").write_text(
        "SQLITE_DB_PATH: wiki.db\nROOT_DIR: wiki\n"
    )
    return root


def db_config(wiki: Path) -> dict:
    with SQLite(wiki.parent / "wiki.db") as database:
        return PageDB(database).load_config()


# ---------------------------------------------------------------------------
# 1. --config refuses bad values
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "item, key",
    [("TAG_CASE=shouty", "TAG_CASE"), ("CHANGE_ONLY=maybe", "CHANGE_ONLY")],
)
def test_config_refuses_bad_value(
    wiki: Path, caplog: pytest.LogCaptureFixture, item: str, key: str
) -> None:
    assert cli(["--config", item]) == 1
    assert key in caplog.text
    assert key not in db_config(wiki)


def test_config_checks_default_type_against_page_types(wiki: Path) -> None:
    assert cli(["--config", "DEFAULT_TYPE=essay"]) == 1
    assert (
        cli(["--config", "PAGE_TYPES=[note, essay]", "DEFAULT_TYPE=essay"]) == 0
    )
    assert db_config(wiki)["DEFAULT_TYPE"] == "essay"


def test_config_still_stores_good_values(wiki: Path) -> None:
    assert cli(["--config", "TAG_CASE=lower"]) == 0
    assert db_config(wiki)["TAG_CASE"] == "lower"


# ---------------------------------------------------------------------------
# 2. --no-change-only / --no-ignore-type-check beat .markdown_linker
# ---------------------------------------------------------------------------


def set_dotfile(wiki: Path, extra: str) -> None:
    (wiki.parent / ".markdown_linker").write_text(
        "SQLITE_DB_PATH: wiki.db\nROOT_DIR: wiki\n" + extra
    )


def test_no_change_only_overrides_dotfile(wiki: Path) -> None:
    set_dotfile(wiki, "CHANGE_ONLY: true\n")
    assert cli(["--no-change-only", "-q"]) == 0
    assert db_config(wiki)["LAST_RUN"]["CHANGE_ONLY"] is False


def test_no_ignore_type_check_overrides_dotfile(wiki: Path) -> None:
    set_dotfile(wiki, "IGNORE_TYPE_CHECK: true\n")
    assert cli(["-q"]) == 0  # untyped pages ignored, as configured
    # pytest's stdin is not a terminal: with the check back on, the run stops
    assert cli(["--no-ignore-type-check", "-q"]) == 3


# ---------------------------------------------------------------------------
# 3 + 5. one warning per skipped page, and a run summary
# ---------------------------------------------------------------------------


def summary(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage() for r in caplog.records if "page(s):" in r.getMessage()
    ]


def test_skipped_page_warned_once_and_summarised(
    wiki: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (wiki / "bad.md").write_text("---\nid:x: y: z\n---\n[A](/a.md)\n")
    (wiki / "a.md").write_text(
        page("a", "Alpha", "[Bad](/bad.md) [B](/b.md)\n")
    )
    caplog.set_level(logging.INFO)
    run(
        str(wiki),
        str(wiki.parent / "wiki.db"),
        RunOptions(ignore_type_check=True),
    )
    assert caplog.text.count("invalid front matter") == 1
    warnings = [
        r.getMessage() for r in caplog.records if r.levelno == logging.WARNING
    ]
    assert "1 page(s) skipped (see warnings above)" in warnings


def test_run_summary_counts_what_changed(
    wiki: Path, caplog: pytest.LogCaptureFixture
) -> None:
    db = str(wiki.parent / "wiki.db")
    caplog.set_level(logging.INFO)
    run(str(wiki), db, RunOptions(default_type="note"))
    assert summary(caplog) == [
        "updated 2 page(s): +1 backlinks, -0 removed, 2 re-typed, 0 skipped"
    ]
    caplog.clear()
    (wiki / "a.md").write_text(
        (wiki / "a.md").read_text().replace("See [Beta](/b.md).", "No link.")
    )
    run(str(wiki), db, RunOptions(dry_run=True))
    assert summary(caplog) == [
        "would update 1 page(s): +0 backlinks, -1 removed, 0 re-typed, 0 skipped"
    ]


# ---------------------------------------------------------------------------
# 4. --dry-run leaves the database file alone
# ---------------------------------------------------------------------------


def fingerprint(path: Path) -> tuple:
    return (
        hashlib.sha256(path.read_bytes()).hexdigest(),
        path.stat().st_mtime_ns,
    )


def test_dry_run_does_not_touch_existing_db(
    wiki: Path, capsys: pytest.CaptureFixture
) -> None:
    db = wiki.parent / "wiki.db"
    assert cli(["--ignore-type-check", "-q"]) == 0
    before = fingerprint(db)
    (wiki / "c.md").write_text(page("c", "Gamma", "[A](/a.md)\n"))
    assert cli(["--dry-run", "--ignore-type-check", "-q"]) == 0
    assert "+ backlink  [Gamma](/c.md)" in capsys.readouterr().out
    assert fingerprint(db) == before


def test_dry_run_does_not_create_db(
    wiki: Path, capsys: pytest.CaptureFixture
) -> None:
    assert cli(["--dry-run", "--ignore-type-check", "-q"]) == 0
    assert "+ backlink  [Alpha](/a.md)" in capsys.readouterr().out
    assert not (wiki.parent / "wiki.db").exists()


def test_settings_read_from_db_without_config_table(tmp_path: Path) -> None:
    import sqlite3

    from markdown_linker.settings import read_db_config

    sqlite3.connect(tmp_path / "x.db").execute(
        "create table t (a)"
    ).connection.commit()
    assert read_db_config(str(tmp_path / "x.db")) == {}
    assert read_db_config(str(tmp_path / "missing.db")) == {}


# ---------------------------------------------------------------------------
# 7a. markdown_linker report
# ---------------------------------------------------------------------------


@pytest.fixture
def messy(wiki: Path) -> Path:
    """One of each problem: a broken link, an orphan, a case-twin tag, an
    untyped page."""
    typed = "type: note\n"
    (wiki / "a.md").write_text(
        page("a", "Alpha", "[B](/b.md) [Gone](/gone.md)\n", typed).replace(
            "tags: t", "tags: Recipe"
        )
    )
    (wiki / "b.md").write_text(page("b", "Beta", "[A](/a.md)\n", typed))
    (wiki / "c.md").write_text(
        page("c", "Gamma").replace("tags: t", "tags: recipe")
    )
    run(
        str(wiki),
        str(wiki.parent / "wiki.db"),
        RunOptions(ignore_type_check=True),
    )
    return wiki


def test_report_lists_each_problem(
    messy: Path, capsys: pytest.CaptureFixture
) -> None:
    db = messy.parent / "wiki.db"
    before = fingerprint(db)
    capsys.readouterr()
    assert cli(["report"]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Broken links: 1",
        "  /a.md -> /gone.md",
        "Pages with no links in or out: 1",
        "  /c.md",
        "Tags that differ only by case: 1",
        "  recipe: Recipe, recipe",
        "Untyped pages: 1",
        "  /c.md",
    ]
    assert fingerprint(db) == before


def test_report_without_database_is_an_error(
    wiki: Path, caplog: pytest.LogCaptureFixture
) -> None:
    assert cli(["report"]) == 1
    assert "run markdown_linker first" in caplog.text
    assert not (wiki.parent / "wiki.db").exists()


# ---------------------------------------------------------------------------
# 7b. markdown_linker move OLD NEW
# ---------------------------------------------------------------------------


def tree(root: Path) -> dict:
    return {
        str(p.relative_to(root)): p.read_text()
        for p in sorted(root.rglob("*.md"))
    }


@pytest.fixture
def linked(wiki: Path) -> Path:
    (wiki / "a.md").write_text(
        page(
            "a",
            "Alpha",
            "See [Beta](/b.md) and [part](/b.md#part).\n\n"
            "```\n[code](/b.md)\n```\n",
        )
    )
    (wiki / "d.md").write_text(
        page("d", "Delta", "[Beta](/b.md)\n").replace(
            "lock: false", "lock: true"
        )
    )
    run(
        str(wiki),
        str(wiki.parent / "wiki.db"),
        RunOptions(ignore_type_check=True),
    )
    return wiki


def test_move_rewrites_links_and_moves_backlinks(
    linked: Path,
    capsys: pytest.CaptureFixture,
    caplog: pytest.LogCaptureFixture,
) -> None:
    assert cli(["move", "/b.md", "/my notes/b2.md", "-q"]) == 0
    assert not (linked / "b.md").exists()
    a = (linked / "a.md").read_text()
    assert "[Beta](</my notes/b2.md>)" in a
    assert "[part](</my notes/b2.md#part>)" in a
    assert "```\n[code](/b.md)\n```" in a  # code is left alone
    assert "[Beta](/b.md)" in (linked / "d.md").read_text()  # locked
    assert "/d.md" in caplog.text and "locked" in caplog.text
    moved = (linked / "my notes" / "b2.md").read_text()
    assert moved.rstrip().endswith("# Backlinks\n\n- [Alpha](/a.md)")
    with SQLite(linked.parent / "wiki.db") as database:
        (row,) = PageDB(database).pull_md(["b"])
    assert row["file_path"] == "/my notes/b2.md"
    out = capsys.readouterr().out
    assert (
        "moved /b.md -> /my notes/b2.md; rewrote 2 link(s) in 1 page(s)" in out
    )


def test_move_accepts_file_system_paths(linked: Path) -> None:
    assert cli(["move", "wiki/b.md", "wiki/c.md", "-q"]) == 0
    assert (linked / "c.md").exists() and "(/c.md)" in (
        linked / "a.md"
    ).read_text()


@pytest.mark.parametrize(
    "args", [["/b.md", "/a.md"], ["/nope.md", "/x.md"], ["/b.md", "/x.txt"]]
)
def test_move_refuses_bad_paths_and_changes_nothing(
    linked: Path, caplog: pytest.LogCaptureFixture, args: list
) -> None:
    before = tree(linked)
    assert cli(["move", *args, "-q"]) == 1
    assert tree(linked) == before
    assert caplog.text


def test_move_dry_run_changes_nothing(
    linked: Path, capsys: pytest.CaptureFixture
) -> None:
    before = tree(linked)
    db = fingerprint(linked.parent / "wiki.db")
    assert cli(["move", "/b.md", "/b2.md", "--dry-run", "-q"]) == 0
    assert tree(linked) == before
    assert fingerprint(linked.parent / "wiki.db") == db
    out = capsys.readouterr().out
    assert (
        "would move /b.md -> /b2.md; would rewrite 2 link(s) in 1 page(s)"
        in out
    )
    assert "  /a.md: 2 link(s)" in out


def test_move_leaves_page_with_bad_front_matter_alone(
    linked: Path, caplog: pytest.LogCaptureFixture
) -> None:
    bad = "---\nid:x: y: z\n---\n[B](/b.md)\n"
    (linked / "bad.md").write_text(bad)
    assert cli(["move", "/b.md", "/b2.md", "-q"]) == 0
    assert (linked / "bad.md").read_text() == bad
    assert "/bad.md is locked" in caplog.text
