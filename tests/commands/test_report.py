"""markdown_linker report: --json, --fail-on, --refresh."""

import json
from pathlib import Path

import pytest

from markdown_linker.commands.report import CHECKS
from markdown_linker.main import cli


def page(uid: str, title: str, body: str = "", extra: str = "") -> str:
    return (
        f"---\nid: {uid}\ntitle: {title}\ntags: t\n{extra}"
        f"backlink: true\nlock: false\n---\n{body}"
    )


@pytest.fixture
def wiki(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A typed wiki with one broken link and nothing else wrong."""
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "wiki"
    root.mkdir()
    typed = "type: note\n"
    (root / "a.md").write_text(
        page("a", "Alpha", "[B](/b.md) [Gone](/gone.md)\n", typed)
    )
    (root / "b.md").write_text(page("b", "Beta", "[A](/a.md)\n", typed))
    (tmp_path / ".markdown_linker").write_text(
        "SQLITE_DB_PATH: wiki.db\nROOT_DIR: wiki\n"
    )
    assert cli(["-q"]) == 0
    return root


def test_check_keys_are_stable() -> None:
    assert [check[0] for check in CHECKS] == [
        "broken",
        "orphans",
        "case_tags",
        "untyped",
    ]


def test_json_output(wiki: Path, capsys) -> None:
    capsys.readouterr()
    assert cli(["report", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "broken": ["/a.md -> /gone.md"],
        "orphans": [],
        "case_tags": [],
        "untyped": [],
    }


@pytest.mark.parametrize(
    "fail_on, code",
    [
        (["broken"], 4),
        (["orphans,untyped"], 0),
        (["case-tags", "broken"], 4),
        (["orphans", "--fail-on", "broken"], 4),
    ],
)
def test_fail_on_exits_4_when_a_chosen_check_finds_something(
    wiki: Path, capsys, fail_on: list, code: int
) -> None:
    assert cli(["report", "--fail-on", *fail_on]) == code
    assert "Broken links: 1" in capsys.readouterr().out  # still printed


def test_fail_on_rejects_unknown_check(wiki: Path) -> None:
    with pytest.raises(SystemExit) as caught:
        cli(["report", "--fail-on", "brokn"])
    assert caught.value.code == 2


def test_fail_on_with_json(wiki: Path, capsys) -> None:
    assert cli(["report", "--json", "--fail-on", "broken"]) == 4
    assert json.loads(capsys.readouterr().out)["broken"]


def test_refresh_runs_first(wiki: Path, capsys) -> None:
    (wiki / "c.md").write_text(page("c", "Gamma", "[Nope](/nope.md)\n"))
    capsys.readouterr()
    assert cli(["report", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["untyped"] == []
    assert cli(["report", "--json", "--refresh"]) == 0
    found = json.loads(capsys.readouterr().out)
    assert found["untyped"] == ["/c.md"]
    assert "/c.md -> /nope.md" in found["broken"]
    assert "[Nope]" in (wiki / "c.md").read_text()


@pytest.mark.type_check_on
def test_refresh_failure_is_returned_and_no_report(wiki: Path, capsys) -> None:
    (wiki / "c.md").write_text(page("c", "Gamma"))
    capsys.readouterr()
    assert cli(["report", "--refresh"]) == 3  # untyped, no terminal
    assert capsys.readouterr().out == ""


def test_refresh_uses_db_flag(wiki: Path, capsys) -> None:
    other = wiki.parent / "other.db"
    assert cli(["report", "--refresh", "--db", str(other), "--json"]) == 0
    assert other.is_file()
