"""Missing page types end to end: run(), the CLI and the git hook."""

import hashlib
import subprocess
import sys
from pathlib import Path

import pytest

from markdown_linker.main import RunOptions, cli, run
from markdown_linker.pipeline.dry_run import DryRunReport, render
from markdown_linker.pipeline.page_type import MissingTypeError
from markdown_linker.sql import PageDB, SQLite

pytestmark = pytest.mark.type_check_on  # TYPE_CHECK true for the CLI


def page_text(uid: str, title: str, body: str = "", extra: str = "") -> str:
    return (
        f"---\nid: {uid}\ntitle: {title}\ntags: t\n{extra}"
        f"backlink: true\nlock: false\n---\n{body}"
    )


@pytest.fixture
def wiki(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "wiki"
    root.mkdir()
    (root / "a.md").write_text(page_text("a", "Alpha", "[B](/b.md)\n"))
    (root / "b.md").write_text(page_text("b", "Beta", extra="type: book\n"))
    return root


def db(wiki: Path) -> Path:
    return wiki.parent / "wiki.db"


def fingerprint(wiki: Path) -> str:
    """Page bytes plus table rows. Not the DB file's bytes: opening it
    rebuilds the mind_map view, and the CLI creates it if missing."""
    data = b"".join(f.read_bytes() for f in sorted(wiki.rglob("*.md")))
    if db(wiki).exists():
        with SQLite(db(wiki)) as database:
            for table in ("md_tracker", "linkage", "page_tag", "config"):
                rows = sorted(map(repr, database.read(table)))
                data += "\n".join(rows).encode()
    return hashlib.sha256(data).hexdigest()


def tracker_types(wiki: Path) -> dict:
    with SQLite(db(wiki)) as database:
        return {r["unique_id"]: r["type"] for r in PageDB(database).pull_md()}


def run_cli(wiki: Path, *args: str) -> subprocess.CompletedProcess:
    """The real CLI in a child process: stdin is not a terminal."""
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "markdown_linker",
            "--root",
            str(wiki),
            "--db",
            str(db(wiki)),
            *args,
        ],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        cwd=wiki.parent,
    )


# ---------------------------------------------------------------------------
# run()
# ---------------------------------------------------------------------------


def test_prompt_answer_is_written_to_page_and_db(wiki: Path) -> None:
    asked = []

    def ask(page, n, total, types):
        asked.append(page.rel_path)
        return "note"

    run(str(wiki), str(db(wiki)), RunOptions(type_check=True), ask=ask)
    assert asked == ["/a.md"]  # /b.md already has a type
    assert "type: note\n" in (wiki / "a.md").read_text()
    assert tracker_types(wiki) == {"a": "note", "b": "book"}


def test_no_terminal_fails_before_changing_anything(wiki: Path) -> None:
    run(str(wiki), str(db(wiki)), RunOptions())
    (wiki / "c.md").write_text(page_text("c", "Gamma", "[A](/a.md)\n"))
    before = fingerprint(wiki)
    with pytest.raises(MissingTypeError) as caught:
        run(
            str(wiki),
            str(db(wiki)),
            RunOptions(validate_database=True, type_check=True),
        )
    assert caught.value.paths == ("/a.md", "/c.md")
    assert fingerprint(wiki) == before


def test_default_type_sets_every_untyped_page(wiki: Path) -> None:
    run(str(wiki), str(db(wiki)), RunOptions(default_type="quote"))
    assert "type: quote\n" in (wiki / "a.md").read_text()
    assert "type: book\n" in (wiki / "b.md").read_text()
    assert tracker_types(wiki) == {"a": "quote", "b": "book"}


def test_type_check_off_keeps_pages_untyped(wiki: Path) -> None:
    run(str(wiki), str(db(wiki)), RunOptions())
    assert "type:" not in (wiki / "a.md").read_text()
    assert tracker_types(wiki)["a"] is None


def test_dry_run_lists_untyped_pages_and_does_not_fail(wiki: Path) -> None:
    before = fingerprint(wiki)
    report = DryRunReport()
    options = RunOptions(dry_run=True, type_check=True)
    run(str(wiki), str(db(wiki)), options, report=report)
    text = render(report)
    assert (
        "Pages without a type: 1 (a real run would ask, or fail without a "
        "terminal)\n  /a.md" in text
    )
    assert fingerprint(wiki) == before


def test_dry_run_with_default_shows_type_added(wiki: Path) -> None:
    report = DryRunReport()
    options = RunOptions(dry_run=True, default_type="note")
    run(str(wiki), str(db(wiki)), options, report=report)
    text = render(report)
    assert "  /a.md\n    ~ front matter  adds date, type" in text
    assert "Pages without a type" not in text
    assert "type:" not in (wiki / "a.md").read_text()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("quiet", [[], ["-q"]])
def test_cli_without_terminal_prints_why_it_failed(
    wiki: Path, quiet: list
) -> None:
    before = fingerprint(wiki)
    result = run_cli(wiki, "--type-check", *quiet)
    assert result.returncode == 3
    assert "run stopped, nothing was changed: 1 page(s) have no type" in (
        result.stderr
    )
    assert "  /a.md\n" in result.stderr
    assert 'Fix: add "type: <one of note, quote, book,' in result.stderr
    assert "--default-type TYPE or --no-type-check" in result.stderr
    assert fingerprint(wiki) == before


def test_cli_default_type_flag(wiki: Path) -> None:
    result = run_cli(wiki, "--default-type", "Idea", "-q")
    assert result.returncode == 0, result.stderr
    assert "type: idea\n" in (wiki / "a.md").read_text()


def test_cli_type_check_is_off_by_default(wiki: Path) -> None:
    assert run_cli(wiki, "-q").returncode == 0
    assert "type:" not in (wiki / "a.md").read_text()


def test_cli_bad_default_type_is_a_settings_error(wiki: Path) -> None:
    result = run_cli(wiki, "--default-type", "essay")
    assert result.returncode == 1
    assert "DEFAULT_TYPE must be one of" in result.stderr


def test_cli_default_type_applies_with_check_off(wiki: Path) -> None:
    result = run_cli(wiki, "--default-type", "note", "--no-type-check", "-q")
    assert result.returncode == 0, result.stderr
    assert "type: note\n" in (wiki / "a.md").read_text()


def test_cli_prompts_when_interactive(
    wiki: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "markdown_linker.commands.cli._interactive", lambda: True
    )
    monkeypatch.setattr("builtins.input", lambda *a: "2")
    assert cli(["--root", str(wiki), "--db", str(db(wiki)), "-q"]) == 0
    assert "type: quote\n" in (wiki / "a.md").read_text()


def test_cli_quit_at_prompt_changes_nothing(
    wiki: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(
        "markdown_linker.commands.cli._interactive", lambda: True
    )
    monkeypatch.setattr("builtins.input", lambda *a: "q")
    before = fingerprint(wiki)
    assert cli(["--root", str(wiki), "--db", str(db(wiki)), "-q"]) == 3
    assert "run stopped at your request, nothing was changed" in caplog.text
    assert fingerprint(wiki) == before
