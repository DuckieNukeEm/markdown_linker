"""``markdown_linker mindmap``: write the page, print the viewer, export."""

import json
from pathlib import Path

import pytest
from conftest import md_page

from markdown_linker.main import cli

MAP = "maps/mind-map.md"


@pytest.fixture
def wiki(site) -> Path:
    """A run has filled the database; no MINDMAP_PAGE_LOC yet."""
    root = site()
    (root / "a.md").write_text(
        md_page("a", "Alpha", "[B](/b.md)\n", "tags: x\n")
    )
    (root / "b.md").write_text(md_page("b", "Beta"))
    assert cli(["-q"]) == 0
    return root


def test_writes_the_page_then_says_unchanged(
    wiki: Path, site, capsys: pytest.CaptureFixture
) -> None:
    site(f"MINDMAP_PAGE_LOC: {MAP}\n")
    capsys.readouterr()
    assert cli(["mindmap"]) == 0
    page = wiki / MAP
    assert "markdown_linker_mind_map" in page.read_text()
    assert capsys.readouterr().out == f"wrote /{MAP}\n"
    stamp = page.stat().st_mtime_ns
    assert cli(["mindmap"]) == 0
    assert capsys.readouterr().out == f"unchanged /{MAP}\n"
    assert page.stat().st_mtime_ns == stamp


def test_page_loc_overrides_the_setting(wiki: Path, site) -> None:
    site(f"MINDMAP_PAGE_LOC: {MAP}\n")
    assert cli(["mindmap", "--page-loc", "other.md", "-q"]) == 0
    assert (wiki / "other.md").exists() and not (wiki / MAP).exists()


def test_no_location_is_an_error(
    wiki: Path, caplog: pytest.LogCaptureFixture
) -> None:
    assert cli(["mindmap"]) == 1
    assert "MINDMAP_PAGE_LOC" in caplog.text and "--page-loc" in caplog.text


def test_dry_run_writes_nothing(
    wiki: Path, capsys: pytest.CaptureFixture
) -> None:
    capsys.readouterr()
    assert cli(["mindmap", "--page-loc", MAP, "--dry-run"]) == 0
    assert not (wiki / MAP).exists()
    assert capsys.readouterr().out == f"would write /{MAP}\n"


def test_missing_database_is_an_error_and_not_created(
    site, caplog: pytest.LogCaptureFixture
) -> None:
    root = site()
    for argv in (["mindmap", "--page-loc", MAP], ["mindmap", "-e"]):
        assert cli(argv) == 1
    assert "run markdown_linker first" in caplog.text
    assert not (root.parent / "wiki.db").exists()


def test_bare_export_is_html_on_stdout(
    wiki: Path, capsys: pytest.CaptureFixture
) -> None:
    capsys.readouterr()
    assert cli(["mindmap", "-e"]) == 0
    assert capsys.readouterr().out.startswith("<!DOCTYPE html>")


def test_export_json(wiki: Path, capsys: pytest.CaptureFixture) -> None:
    capsys.readouterr()
    assert cli(["mindmap", "--export", "json"]) == 0
    graph = json.loads(capsys.readouterr().out)
    assert {n["title"] for n in graph["nodes"]} == {"Alpha", "Beta", "x"}
    assert len(graph["edges"]) == 2


def test_export_to_file_leaves_db_alone(wiki: Path) -> None:
    db = wiki.parent / "wiki.db"
    before = db.read_bytes()
    assert cli(["mindmap", "-e", "dot", "-o", "out/map.dot"]) == 0
    assert '"a" -> "b";' in (wiki.parent / "out" / "map.dot").read_text()
    assert db.read_bytes() == before


@pytest.mark.parametrize(
    "argv",
    [
        ["mindmap", "-e", "png"],
        ["mindmap", "--snippet", "-e"],
        ["mindmap", "-o", "x.html"],  # -o needs --export
    ],
)
def test_bad_combinations_are_usage_errors(wiki: Path, argv) -> None:
    with pytest.raises(SystemExit) as exc:
        cli(argv)
    assert exc.value.code == 2
