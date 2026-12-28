"""--dry-run reports which pages and table rows would change, writing nothing."""

from pathlib import Path

import pytest

from markdown_linker.dry_run import (
    DryRunReport,
    TableChange,
    diff_tables,
    render,
)
from markdown_linker.main import RunOptions, cli, run
from markdown_linker.sql import PageDB, SQLite


def page_text(uid: str, title: str, body: str = "", tags: str = "t") -> str:
    return (
        f"---\nid: {uid}\ntitle: {title}\ntags: {tags}\n"
        f"backlink: true\nlock: false\n---\n{body}"
    )


class Wiki:
    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path / "wiki"
        self.root.mkdir()
        self.db = tmp_path / "wiki.db"

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel.lstrip("/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def read(self, rel: str) -> str:
        return (self.root / rel.lstrip("/")).read_text(encoding="utf-8")

    def run(self, **kwargs) -> list[str]:
        kwargs.setdefault("ignore_type_check", True)  # see conftest.py
        return run(str(self.root), str(self.db), RunOptions(**kwargs))

    def dry(self, **kwargs) -> str:
        report = DryRunReport()
        kwargs.setdefault("ignore_type_check", True)
        options = RunOptions(dry_run=True, **kwargs)
        run(str(self.root), str(self.db), options, report=report)
        return render(report)

    def rows(self, table: str) -> list[dict]:
        with SQLite(self.db) as database:
            return database.read(table)


@pytest.fixture
def wiki(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Wiki:
    monkeypatch.chdir(tmp_path)
    w = Wiki(tmp_path)
    w.write("/a.md", page_text("a", "Alpha", "See [Beta](/b.md).\n"))
    w.write("/b.md", page_text("b", "Beta", "Just text.\n"))
    return w


# ---------------------------------------------------------------------------
# diff_tables on plain snapshots
# ---------------------------------------------------------------------------

ROW = {"unique_id": "a", "title": "A", "links_nbr": 0, "update_datetime": "t1"}


def snap(*rows: dict) -> dict:
    return {"md_tracker": {(r["unique_id"],): r for r in rows}}


def test_diff_tables_insert_update_delete() -> None:
    gone = {**ROW, "unique_id": "x", "title": "X"}
    before = snap(ROW, gone)
    after = snap({**ROW, "links_nbr": 2}, {**ROW, "unique_id": "n"})
    assert diff_tables(before, after) == [
        TableChange(
            "md_tracker",
            "insert",
            "unique_id=n",
            (("title", None, "A"), ("links_nbr", None, 0)),
        ),
        TableChange(
            "md_tracker", "update", "unique_id=a", (("links_nbr", 0, 2),)
        ),
        TableChange(
            "md_tracker",
            "delete",
            "unique_id=x",
            (("title", "X", None), ("links_nbr", 0, None)),
        ),
    ]


def test_diff_tables_ignores_timestamp_only_changes() -> None:
    assert diff_tables(snap(ROW), snap({**ROW, "update_datetime": "t2"})) == []


# ---------------------------------------------------------------------------
# run(..., report=...) end to end
# ---------------------------------------------------------------------------


def test_first_dry_run_reports_backlink_and_inserts(wiki: Wiki) -> None:
    before_b = wiki.read("/b.md")
    text = wiki.dry()
    assert text.startswith(
        "DRY RUN: no pages written, no database changes kept."
    )
    assert (
        "Pages: 1 would change\n  /b.md\n    + backlink  [Alpha](/a.md)" in text
    )
    assert "insert  unique_id=a  file_path=/a.md  title=Alpha" in text
    assert "insert  unique_id=b" in text
    assert "insert  source_id=a  source_to_target_link=/b.md" in text
    assert "insert  page_id=a  tag=t" in text
    assert wiki.read("/b.md") == before_b
    assert wiki.rows("md_tracker") == [] and wiki.rows("linkage") == []


def test_dry_run_reports_removed_backlink_and_deletes(wiki: Wiki) -> None:
    wiki.run()
    wiki.write("/a.md", page_text("a", "Alpha", "No links now.\n"))
    before_b = wiki.read("/b.md")
    text = wiki.dry(markdown_list=("/a.md",))
    assert "  /b.md\n    - backlink  [Alpha](/a.md)" in text
    assert "delete  source_id=a  source_to_target_link=/b.md" in text
    assert "update  unique_id=a  links_nbr 1 -> 0" in text
    assert wiki.read("/b.md") == before_b  # untouched on disk


def test_dry_run_reports_retitled_backlink(wiki: Wiki) -> None:
    wiki.run()
    wiki.write("/a.md", page_text("a", "Alpha Two", "See [Beta](/b.md).\n"))
    text = wiki.dry()
    assert (
        '~ backlink  [Alpha Two](/a.md)  title "Alpha" -> "Alpha Two"' in text
    )


def test_dry_run_reports_deleted_page_rows(wiki: Wiki) -> None:
    wiki.run()
    (wiki.root / "a.md").unlink()
    text = wiki.dry(markdown_list=("/b.md",), deleted_list=("/a.md",))
    assert "delete  unique_id=a  file_path=/a.md" in text
    assert "delete  page_id=a  tag=t" in text
    assert "    - backlink  [Alpha](/a.md)" in text


def test_dry_run_reports_front_matter_changes(wiki: Wiki) -> None:
    wiki.write("/c.md", "---\ntitle: Gamma\ntags: ML, AI\n---\nBody\n")
    text = wiki.dry(tag_case="lower")
    assert "  /c.md\n    ~ front matter  adds backlink, date, id, lock" in text
    assert '~ front matter  tags "ML, AI" -> "ml, ai"' in text


def test_dry_run_with_nothing_to_do(wiki: Wiki) -> None:
    wiki.run()
    text = wiki.dry()
    assert "Pages: none" in text and "Tables: none" in text


def test_dry_run_reports_mind_map_page(wiki: Wiki) -> None:
    text = wiki.dry(mindmap_page_loc="/map.md")
    assert "  /map.md\n    ~ mind map regenerated" in text


def test_run_without_report_is_unchanged(wiki: Wiki) -> None:
    assert wiki.run(dry_run=True) == ["/b.md"]


@pytest.mark.parametrize("quiet", [[], ["-q"]])
def test_cli_dry_run_prints_report(
    wiki: Wiki, capsys: pytest.CaptureFixture, quiet: list
) -> None:
    args = ["--root", str(wiki.root), "--db", str(wiki.db), "--dry-run"]
    assert cli([*args, *quiet]) == 0
    out = capsys.readouterr().out
    assert "DRY RUN" in out and "+ backlink  [Alpha](/a.md)" in out
    with SQLite(wiki.db) as database:
        assert PageDB(database).pull_md() == []


def test_cli_real_run_prints_no_report(
    wiki: Wiki, capsys: pytest.CaptureFixture
) -> None:
    cli(["--root", str(wiki.root), "--db", str(wiki.db), "-q"])
    assert "DRY RUN" not in capsys.readouterr().out


def test_dry_run_does_not_report_wiki_js_dates_as_changed(wiki: Wiki) -> None:
    dated = "---\nid: b\ntitle: Beta\ntags: t\ndate: 2026-10-11T17:12:13.033Z\n"
    wiki.write("/b.md", dated + "backlink: true\nlock: false\n---\nText\n")
    text = wiki.dry()
    assert "+ backlink  [Alpha](/a.md)" in text
    # The page is re-dated (it gains a backlink); the old date must still be
    # read as written, not as a parsed datetime ("... +00:00").
    assert (
        'date "2026-10-11T17:12:13.033Z" -> "2026-12-27T15:04:05.123Z"' in text
    )
    assert "+00:00" not in text
