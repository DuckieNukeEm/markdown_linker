"""End-to-end runs of markdown_linker.pipeline.run.run against a temporary
wiki."""

import dataclasses
import os
import time
from pathlib import Path

import pytest

from markdown_linker.book import DuplicateIdError
from markdown_linker.generated.mind_map import parse_page
from markdown_linker.main import RunOptions, cli, run, select_files
from markdown_linker.sql import PageDB, SQLite


def page_text(
    uid: str, title: str, body: str = "", backlink: bool = True
) -> str:
    flag = "true" if backlink else "false"
    return (
        f"---\nid: {uid}\ntitle: {title}\ntags: t\n"
        f"backlink: {flag}\nlock: false\n---\n{body}"
    )


class Wiki:
    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path / "wiki"
        self.root.mkdir()
        self.db = tmp_path / "wiki.db"

    def write(self, rel: str, text: str) -> Path:
        path = self.root / rel.lstrip("/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def read(self, rel: str) -> str:
        return (self.root / rel.lstrip("/")).read_text(encoding="utf-8")

    @property
    def args(self) -> list[str]:
        return ["--root", str(self.root), "--db", str(self.db)]

    def run(self, **kwargs) -> list[str]:
        return run(str(self.root), str(self.db), RunOptions(**kwargs))

    def linkage(self) -> set[tuple]:
        with SQLite(self.db) as database:
            return {
                (r["source_id"], r["source_to_target_link"], r["is_backlink"])
                for r in database.read("linkage")
            }

    def tracker(self) -> dict[str, dict]:
        with SQLite(self.db) as database:
            return {r["unique_id"]: r for r in PageDB(database).pull_md()}


@pytest.fixture
def wiki(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Wiki:
    monkeypatch.chdir(tmp_path)  # no stray .markdown_linker above the test
    w = Wiki(tmp_path)
    w.write("/a.md", page_text("a", "Alpha", "See [Beta](/b.md).\n"))
    w.write("/b.md", page_text("b", "Beta", "Just text.\n"))
    return w


BETA_WITH_BACKLINK = page_text("b", "Beta", "Just text.\n") + (
    "\n# Backlinks\n\n- [Alpha](/a.md)\n"
)

# A page markdown_linker rewrites gets date: = the frozen clock (tests/conftest.py).
BETA_REWRITTEN = BETA_WITH_BACKLINK.replace(
    "lock: false\n", "lock: false\ndate: 2026-12-27T15:04:05.123Z\n"
)


def test_first_run_adds_backlink_and_records_links(wiki: Wiki) -> None:
    assert wiki.run() == ["/b.md"]
    assert wiki.read("/b.md") == BETA_REWRITTEN
    assert wiki.linkage() == {("a", "/b.md", 0), ("b", "/a.md", 1)}
    tracker = wiki.tracker()
    assert tracker["a"]["links_nbr"] == 1
    assert tracker["b"]["backlinks_nbr"] == 1


def test_second_run_changes_nothing(wiki: Wiki) -> None:
    wiki.run()
    before = (wiki.read("/a.md"), wiki.read("/b.md"))
    assert wiki.run() == []
    assert (wiki.read("/a.md"), wiki.read("/b.md")) == before


def test_removed_link_removes_backlink(wiki: Wiki) -> None:
    wiki.run()
    wiki.write("/a.md", page_text("a", "Alpha", "No links now.\n"))
    assert wiki.run() == ["/b.md"]
    assert "# Backlinks" not in wiki.read("/b.md")
    assert wiki.linkage() == set()


def test_stale_backlink_already_in_file_is_removed(wiki: Wiki) -> None:
    # Left over from the old tool: c is listed, but c does not link to b.
    wiki.write("/c.md", page_text("c", "Gamma", "nothing\n"))
    wiki.write("/b.md", BETA_WITH_BACKLINK + "- [Gamma](/c.md)\n")
    wiki.run()
    assert wiki.read("/b.md") == BETA_REWRITTEN


def test_backlink_to_missing_page_is_removed(wiki: Wiki) -> None:
    wiki.write("/b.md", BETA_WITH_BACKLINK + "- [Ghost](/ghost.md)\n")
    wiki.run()
    assert wiki.read("/b.md") == BETA_REWRITTEN


def test_broken_image_and_external_links_get_no_backlinks(wiki: Wiki) -> None:
    wiki.write("/img.png", "png")
    body = "[x](/missing.md) ![i](/img.png) [w](https://x.org) [B](/b.md)\n"
    wiki.write("/a.md", page_text("a", "Alpha", body))
    wiki.run()
    assert not (wiki.root / "missing.md").exists()
    assert wiki.read("/img.png") == "png"
    assert {(s, link) for s, link, back in wiki.linkage() if not back} == {
        ("a", "/missing.md"),
        ("a", "/img.png"),
        ("a", "https://x.org"),
        ("a", "/b.md"),
    }


def test_status_updates_when_broken_link_is_fixed(wiki: Wiki) -> None:
    wiki.write("/a.md", page_text("a", "Alpha", "[C](/c.md)\n"))
    wiki.run()
    wiki.write("/c.md", page_text("c", "Gamma"))
    wiki.run()
    assert "- [Alpha](/a.md)" in wiki.read("/c.md")


def test_anchor_link_creates_backlink(wiki: Wiki) -> None:
    wiki.write("/a.md", page_text("a", "Alpha", "[B](/b.md#part)\n"))
    wiki.run()
    assert wiki.read("/b.md") == BETA_REWRITTEN


def test_target_with_backlink_false_gets_none(wiki: Wiki) -> None:
    wiki.write("/b.md", page_text("b", "Beta", "Just text.\n", backlink=False))
    wiki.run()
    assert "# Backlinks" not in wiki.read("/b.md")


def test_html_target_only_when_type_allowed(wiki: Wiki) -> None:
    wiki.write("/p.html", page_text("p", "Page"))
    wiki.write("/a.md", page_text("a", "Alpha", "[P](/p.html)\n"))
    wiki.run()
    assert "# Backlinks" not in wiki.read("/p.html")
    wiki.run(backlink_file_types=(".md", ".html"))
    assert "- [Alpha](/a.md)" in wiki.read("/p.html")


def test_deleted_list_cleans_up(wiki: Wiki) -> None:
    wiki.run()
    (wiki.root / "a.md").unlink()
    wiki.run(deleted_list=["/a.md"])
    assert "# Backlinks" not in wiki.read("/b.md")
    assert "a" not in wiki.tracker()
    assert wiki.linkage() == set()


def test_validate_database_finds_deleted_file(wiki: Wiki) -> None:
    wiki.run()
    (wiki.root / "a.md").unlink()
    wiki.run(validate_database=True)
    assert "# Backlinks" not in wiki.read("/b.md")
    assert set(wiki.tracker()) == {"b"}


def test_validate_database_handles_moved_file(wiki: Wiki) -> None:
    wiki.run()
    (wiki.root / "a.md").rename(wiki.root / "sub.md")
    wiki.run(validate_database=True)
    assert wiki.read("/b.md").endswith("- [Alpha](/sub.md)\n")
    assert wiki.tracker()["a"]["file_path"] == "/sub.md"


def test_duplicate_ids_stop_the_run_before_any_write(wiki: Wiki) -> None:
    wiki.write("/copy.md", page_text("a", "Copy", "[B](/b.md)\n"))
    before = wiki.read("/b.md")
    with pytest.raises(DuplicateIdError):
        wiki.run()
    assert wiki.read("/b.md") == before


def test_bad_front_matter_page_is_skipped(wiki: Wiki) -> None:
    wiki.write("/bad.md", "---\ntags: a: b\n---\n[B](/b.md)\n")
    wiki.run()
    assert wiki.read("/b.md") == BETA_REWRITTEN
    assert wiki.read("/bad.md") == "---\ntags: a: b\n---\n[B](/b.md)\n"


def test_page_without_id_gets_one(wiki: Wiki) -> None:
    wiki.write("/new.md", "# New\n\n[B](/b.md)\n")
    wiki.run()
    text = wiki.read("/new.md")
    assert text.startswith("---\nid: ")
    assert "- [New](/new.md)" not in wiki.read("/b.md")  # no title -> path
    assert "(/new.md)" in wiki.read("/b.md")


def test_dry_run_writes_no_files_and_no_database(wiki: Wiki) -> None:
    before = (wiki.read("/a.md"), wiki.read("/b.md"))
    assert wiki.run(dry_run=True) == ["/b.md"]
    assert (wiki.read("/a.md"), wiki.read("/b.md")) == before
    assert wiki.linkage() == set()


def test_markdown_list_limits_pages_but_opens_targets(wiki: Wiki) -> None:
    assert wiki.run(markdown_list=["/a.md"]) == ["/b.md"]
    assert wiki.read("/b.md") == BETA_REWRITTEN


def test_external_link_in_backlinks_section_is_dropped(wiki: Wiki) -> None:
    wiki.write("/b.md", BETA_WITH_BACKLINK + "- [Web](https://x.org)\n")
    wiki.run()
    assert wiki.read("/b.md") == BETA_REWRITTEN


def test_old_backlink_without_leading_slash_is_normalised(wiki: Wiki) -> None:
    wiki.write(
        "/b.md",
        page_text("b", "Beta", "Just text.\n")
        + "\n# Backlinks\n\n- [Alpha](a.md)\n",
    )
    wiki.run()
    assert wiki.read("/b.md") == BETA_REWRITTEN
    assert ("b", "/a.md", 1) in wiki.linkage()


def test_self_link_gets_no_backlink(wiki: Wiki) -> None:
    wiki.write("/a.md", page_text("a", "Alpha", "[me](/a.md)\n"))
    wiki.run()
    assert "# Backlinks" not in wiki.read("/a.md")


def test_renamed_title_updates_backlink_text(wiki: Wiki) -> None:
    wiki.run()
    wiki.write("/a.md", page_text("a", "Alpha Prime", "See [Beta](/b.md).\n"))
    assert wiki.run() == ["/b.md"]
    assert wiki.read("/b.md").endswith("- [Alpha Prime](/a.md)\n")


def test_deleted_page_with_its_own_backlinks_cleans_up(wiki: Wiki) -> None:
    wiki.write("/c.md", page_text("c", "Gamma", "[A](/a.md)\n"))
    wiki.run()  # a's backlinks now list c
    (wiki.root / "a.md").unlink()
    wiki.run(deleted_list=["/a.md"])
    assert {link for _, link, _ in wiki.linkage()} == {"/a.md"}  # c's link
    assert "a" not in wiki.tracker()


def test_cli_runs_and_reports(wiki: Wiki) -> None:
    assert cli([*wiki.args, "-q"]) == 0
    assert wiki.read("/b.md") == BETA_REWRITTEN


def test_cli_dry_run(wiki: Wiki) -> None:
    before = wiki.read("/b.md")
    assert cli([*wiki.args, "--dry-run"]) == 0
    assert wiki.read("/b.md") == before


def test_cli_duplicate_ids_exit_code(wiki: Wiki) -> None:
    wiki.write("/copy.md", page_text("a", "Copy"))
    assert cli(wiki.args) == 2


def test_cli_validate_deleted_and_types(wiki: Wiki) -> None:
    wiki.run()
    (wiki.root / "a.md").unlink()
    args = [*wiki.args, "--validate-database"]
    assert cli(args + ["--deleted", "/a.md", "--types", ".md"]) == 0
    assert "# Backlinks" not in wiki.read("/b.md")


# ---------------------------------------------------------------------------
# lock / backlink flags
# ---------------------------------------------------------------------------


def flagged(uid: str, title: str, body: str = "", **flags: str) -> str:
    values = {"backlink": "true", "lock": "false", **flags}
    return (
        f"---\nid: {uid}\ntitle: {title}\ntags: t\n"
        f"backlink: {values['backlink']}\nlock: {values['lock']}\n---\n{body}"
    )


def test_locked_page_never_gets_backlinks(wiki: Wiki) -> None:
    locked = flagged("b", "Beta", "Just text.\n", lock="true")
    wiki.write("/b.md", locked)
    assert wiki.run() == []
    assert wiki.read("/b.md") == locked
    assert ("a", "/b.md", 0) in wiki.linkage()
    assert ("b", "/a.md", 1) not in wiki.linkage()


def test_locked_page_keeps_stale_backlinks(wiki: Wiki) -> None:
    locked = flagged("b", "Beta", "x\n", lock="true") + (
        "\n# Backlinks\n\n- [Ghost](/ghost.md)\n"
    )
    wiki.write("/b.md", locked)
    wiki.run()
    assert wiki.read("/b.md") == locked


def test_locked_page_missing_id_is_skipped(wiki: Wiki) -> None:
    text = "---\ntitle: Locked\nlock: true\n---\n[B](/b.md)\n"
    wiki.write("/l.md", text)
    wiki.run()
    assert wiki.read("/l.md") == text
    assert "(/l.md)" not in wiki.read("/b.md")


def test_locked_source_page_still_creates_backlinks(wiki: Wiki) -> None:
    wiki.write(
        "/a.md", flagged("a", "Alpha", "See [Beta](/b.md).\n", lock="true")
    )
    assert wiki.run() == ["/b.md"]
    assert wiki.read("/b.md") == BETA_REWRITTEN


def test_locked_page_untouched_when_linked_page_deleted(wiki: Wiki) -> None:
    wiki.run()
    wiki.write("/b.md", BETA_WITH_BACKLINK.replace("lock: false", "lock: true"))
    before = wiki.read("/b.md")
    (wiki.root / "a.md").unlink()
    wiki.run(deleted_list=["/a.md"])
    assert wiki.read("/b.md") == before


def test_backlink_false_removes_existing_backlinks(wiki: Wiki) -> None:
    wiki.run()
    wiki.write(
        "/b.md", BETA_WITH_BACKLINK.replace("backlink: true", "backlink: false")
    )
    assert wiki.run() == ["/b.md"]
    assert (
        wiki.read("/b.md")
        == flagged("b", "Beta", "Just text.\n", backlink="false").replace(
            "lock: false\n", "lock: false\ndate: 2026-12-27T15:04:05.123Z\n"
        )
        + "\n"
    )
    assert ("b", "/a.md", 1) not in wiki.linkage()
    assert wiki.run() == []


def test_backlink_false_and_locked_is_untouched(wiki: Wiki) -> None:
    text = BETA_WITH_BACKLINK.replace("backlink: true", "backlink: false")
    text = text.replace("lock: false", "lock: true")
    wiki.write("/b.md", text)
    wiki.run()
    assert wiki.read("/b.md") == text


def test_locked_page_keeps_backlink_after_source_drops_link(wiki: Wiki) -> None:
    wiki.run()
    locked = BETA_WITH_BACKLINK.replace("lock: false", "lock: true")
    wiki.write("/b.md", locked)
    wiki.write("/a.md", page_text("a", "Alpha", "No links now.\n"))
    wiki.run()
    assert wiki.read("/b.md") == locked


# ---------------------------------------------------------------------------
# config
# ---------------------------------------------------------------------------


def config(wiki: Wiki) -> dict:
    with SQLite(wiki.db) as database:
        return PageDB(database).load_config()


def test_run_stores_its_inputs_in_config(wiki: Wiki) -> None:
    wiki.run(markdown_list=["/a.md"], backlink_file_types=(".md", ".html"))
    stored = config(wiki)
    assert isinstance(stored.pop("LAST_UPDATE"), str)
    assert stored.pop("LAST_RUN") == {
        "ROOT_DIR": str(wiki.root.resolve()),
        "SQLITE_DB_PATH": str(wiki.db),
        "MARKDOWN_LIST": ["/a.md"],
        "VALIDATE_DATABASE": False,
        "DELETED_LIST": [],
        "BACKLINK_FILE_TYPES": [".md", ".html"],
        "DRY_RUN": False,
        "CHANGE_ONLY": False,
        "TAG_CASE": "keep",
        "PAGE_TYPES": [
            "note",
            "quote",
            "book",
            "landing",
            "recipe",
            "idea",
            "plan",
            "connection",
            "howto",
            "chapter",
        ],
        "MINDMAP_PAGE_LOC": None,
        "DEFAULT_TYPE": None,
        "TYPE_CHECK": False,
        "PROPAGATE_TITLES": False,
        "BACKLINK_CONTEXT": False,
        "BACKLINK_GROUP_BY_TYPE": False,
        "TAG_PAGES_DIR": None,
    }
    assert stored == {}


def test_next_run_overwrites_config(wiki: Wiki) -> None:
    wiki.run(markdown_list=["/a.md"])
    wiki.run(validate_database=True)
    stored = config(wiki)["LAST_RUN"]
    assert stored["MARKDOWN_LIST"] is None  # every page
    assert stored["VALIDATE_DATABASE"] is True


def test_dry_run_does_not_store_config(wiki: Wiki) -> None:
    wiki.run(dry_run=True)
    assert config(wiki) == {}


# ---------------------------------------------------------------------------
# change only
# ---------------------------------------------------------------------------


def age(path: Path, seconds: float) -> None:
    """Shift a file's modification time by ``seconds`` from now."""
    stamp = time.time() + seconds
    os.utime(path, (stamp, stamp))


def age_all(wiki: Wiki, seconds: float) -> None:
    for path in wiki.root.rglob("*.md"):
        age(path, seconds)


def test_change_only_processes_only_newer_files(wiki: Wiki) -> None:
    wiki.run()
    wiki.write("/c.md", page_text("c", "Gamma", "[A](/a.md)\n"))
    # b holds a stale backlink a full run would fix; it is old, so untouched.
    wiki.write("/b.md", BETA_WITH_BACKLINK + "- [Ghost](/ghost.md)\n")
    age_all(wiki, -3600)
    age(wiki.root / "c.md", 3600)
    assert wiki.run(change_only=True) == ["/a.md"]
    assert "- [Gamma](/c.md)" in wiki.read("/a.md")
    assert "Ghost" in wiki.read("/b.md")


def test_change_only_with_nothing_newer_does_nothing(wiki: Wiki) -> None:
    wiki.run()
    wiki.write("/b.md", BETA_WITH_BACKLINK + "- [Ghost](/ghost.md)\n")
    age_all(wiki, -3600)
    assert wiki.run(change_only=True) == []
    assert "Ghost" in wiki.read("/b.md")


def test_change_only_on_empty_database_processes_everything(wiki: Wiki) -> None:
    assert wiki.run(change_only=True) == ["/b.md"]


def test_change_only_filters_given_markdown_list(wiki: Wiki) -> None:
    wiki.run()
    wiki.write("/c.md", page_text("c", "Gamma", "[A](/a.md)\n"))
    wiki.write("/d.md", page_text("d", "Delta", "[A](/a.md)\n"))
    age_all(wiki, -3600)
    age(wiki.root / "c.md", 3600)
    age(wiki.root / "d.md", 3600)
    wiki.run(markdown_list=["/c.md", "/b.md"], change_only=True)
    assert "- [Gamma](/c.md)" in wiki.read("/a.md")
    assert "Delta" not in wiki.read("/a.md")


def test_validate_database_overrides_change_only(wiki: Wiki) -> None:
    wiki.run()
    wiki.write("/b.md", BETA_WITH_BACKLINK + "- [Ghost](/ghost.md)\n")
    age_all(wiki, -3600)
    wiki.run(change_only=True, validate_database=True)
    assert "Ghost" not in wiki.read("/b.md")


def test_change_only_is_stored_in_config(wiki: Wiki) -> None:
    wiki.run(change_only=True)
    assert config(wiki)["LAST_RUN"]["CHANGE_ONLY"] is True


def test_cli_change_only(wiki: Wiki) -> None:
    wiki.run()
    age_all(wiki, -3600)
    assert cli([*wiki.args, "--change-only", "-q"]) == 0
    assert config(wiki)["LAST_RUN"]["CHANGE_ONLY"] is True


def selected(wiki: Wiki, **kwargs) -> list[str]:
    with SQLite(wiki.db) as database:
        return select_files(
            PageDB(database), str(wiki.root.resolve()), (".md",), **kwargs
        )


def test_pages_saved_by_a_run_are_not_changed_for_the_next(wiki: Wiki) -> None:
    assert wiki.run() == ["/b.md"]  # writes b after stamping its rows
    assert selected(wiki, change_only=True) == []


def test_page_edited_after_run_is_selected(wiki: Wiki) -> None:
    wiki.run()
    path = wiki.root / "a.md"
    age(path, 5)
    assert selected(wiki, change_only=True) == [str(path)]


def test_last_update_is_stamped_last(wiki: Wiki) -> None:
    wiki.run()
    with SQLite(wiki.db) as database:
        page_db = PageDB(database)
        stamp = page_db.last_update()
        newest_row = max(
            r["update_datetime"]
            for r in page_db.pull_md() + database.read("linkage")
        )
    assert stamp.isoformat() > newest_row
    assert stamp.timestamp() >= (wiki.root / "b.md").stat().st_mtime


# ---------------------------------------------------------------------------
# config set / unset --in-db, and .markdown_linker
# ---------------------------------------------------------------------------


def db_args(wiki: Wiki) -> list[str]:
    return ["--db", str(wiki.db)]


def write_dotfile(wiki: Wiki, extra: str = "") -> None:
    text = f"SQLITE_DB_PATH: wiki.db\nROOT_DIR: wiki\n{extra}"
    (wiki.root.parent / ".markdown_linker").write_text(text, encoding="utf-8")


def in_db(action: str, wiki: Wiki, *items: str) -> int:
    return cli(["config", action, "--in-db", *db_args(wiki), *items])


def test_cli_config_stores_values_without_running(wiki: Wiki) -> None:
    before = wiki.read("/b.md")
    items = [
        "ROOT_DIR=x",
        "CHANGE_ONLY=true",
        "BACKLINK_FILE_TYPES=[.md, .html]",
    ]
    assert in_db("set", wiki, *items) == 0
    assert config(wiki) == {
        "ROOT_DIR": "x",
        "CHANGE_ONLY": True,
        "BACKLINK_FILE_TYPES": [".md", ".html"],
    }
    assert wiki.read("/b.md") == before


def test_cli_del_config_single_and_list(wiki: Wiki) -> None:
    in_db("set", wiki, "TAG_CASE=lower", "CHANGE_ONLY=true", "ROOT_DIR=x")
    assert in_db("unset", wiki, "TAG_CASE") == 0
    assert in_db("unset", wiki, "CHANGE_ONLY", "ROOT_DIR", "DEFAULT_TYPE") == 0
    assert config(wiki) == {}


@pytest.mark.parametrize("action", ["set", "unset"])
@pytest.mark.parametrize("key", ["SQLITE_DB_PATH", "LAST_UPDATE", "LAST_RUN"])
def test_cli_rejects_reserved_keys(wiki: Wiki, action: str, key: str) -> None:
    assert in_db(action, wiki, f"{key}=x" if action == "set" else key) == 1
    assert not wiki.db.exists()


def test_cli_rejects_bad_assignment(wiki: Wiki) -> None:
    assert cli(["config", "set", "--in-db", *db_args(wiki), "novalue"]) == 1


def test_cli_without_database_fails(wiki: Wiki) -> None:
    assert cli(["--root", str(wiki.root)]) == 1


def test_cli_without_root_fails(wiki: Wiki) -> None:
    assert cli(db_args(wiki)) == 1


def test_config_root_dir_is_used_by_next_run(wiki: Wiki) -> None:
    cli(["config", "set", "--in-db", *db_args(wiki), f"ROOT_DIR={wiki.root}"])
    assert cli([*db_args(wiki), "-q"]) == 0
    assert wiki.read("/b.md") == BETA_REWRITTEN


def test_run_does_not_clobber_user_config(wiki: Wiki) -> None:
    in_db("set", wiki, "TAG_CASE=upper", "ROOT_DIR=/elsewhere")
    wiki.run()
    stored = config(wiki)
    assert stored["TAG_CASE"] == "upper"
    assert stored["ROOT_DIR"] == "/elsewhere"


def test_dotfile_alone_is_enough(wiki: Wiki) -> None:
    write_dotfile(wiki)
    assert cli(["-q"]) == 0
    assert wiki.read("/b.md") == BETA_REWRITTEN


def html_wiki(wiki: Wiki) -> None:
    wiki.write("/p.html", page_text("p", "Page"))
    wiki.write("/a.md", page_text("a", "Alpha", "[P](/p.html)\n"))


def test_dotfile_beats_config_table(wiki: Wiki) -> None:
    html_wiki(wiki)
    write_dotfile(wiki, "BACKLINK_FILE_TYPES: [.md]\n")
    cli(["config", "set", "--in-db", "BACKLINK_FILE_TYPES=[.md, .html]"])
    assert cli(["-q"]) == 0
    assert "# Backlinks" not in wiki.read("/p.html")


def test_cli_flag_beats_dotfile(wiki: Wiki) -> None:
    html_wiki(wiki)
    write_dotfile(wiki, "BACKLINK_FILE_TYPES: [.md]\n")
    assert cli(["--types", ".md", ".html", "-q"]) == 0
    assert "- [Alpha](/a.md)" in wiki.read("/p.html")


def test_config_table_used_when_dotfile_silent(wiki: Wiki) -> None:
    html_wiki(wiki)
    write_dotfile(wiki)
    cli(["config", "set", "--in-db", "BACKLINK_FILE_TYPES=[.md, .html]"])
    assert cli(["-q"]) == 0
    assert "- [Alpha](/a.md)" in wiki.read("/p.html")


def test_help_lays_out_how_it_works(capsys: pytest.CaptureFixture) -> None:
    with pytest.raises(SystemExit):
        cli(["--help"])
    out = capsys.readouterr().out
    for heading in (
        "HOW IT WORKS",
        "WHERE SETTINGS COME FROM",
        ".markdown_linker",
        "COMMANDS",
        "GIT PRE-COMMIT HOOK",
        "EXIT CODES",
    ):
        assert heading in out


# ---------------------------------------------------------------------------
# tag case and mind map
# ---------------------------------------------------------------------------


def tags_in_db(wiki: Wiki, uid: str) -> list[str]:
    with SQLite(wiki.db) as database:
        return PageDB(database).pull_tags(uid)


def test_tag_case_rewrites_pages_and_db(wiki: Wiki) -> None:
    wiki.write(
        "/a.md",
        page_text("a", "Alpha", "See [Beta](/b.md).\n").replace(
            "tags: t", "tags: machine learning, AI"
        ),
    )
    assert sorted(wiki.run(tag_case="proper")) == ["/a.md", "/b.md"]
    assert "tags: Machine Learning, Ai\n" in wiki.read("/a.md")
    assert "tags: T\n" in wiki.read("/b.md")
    assert tags_in_db(wiki, "a") == ["Machine Learning", "Ai"]


def test_tag_case_keep_leaves_pages_alone(wiki: Wiki) -> None:
    wiki.run()
    assert "tags: t\n" in wiki.read("/a.md")
    assert tags_in_db(wiki, "a") == ["t"]


def test_locked_page_tags_recased_in_db_only(wiki: Wiki) -> None:
    locked = page_text("c", "Gamma", "[B](/b.md)\n").replace(
        "lock: false", "lock: true"
    )
    wiki.write("/c.md", locked)
    wiki.run(tag_case="upper")
    assert wiki.read("/c.md") == locked
    assert tags_in_db(wiki, "c") == ["T"]


def test_tag_case_only_touches_pages_that_are_read(wiki: Wiki) -> None:
    wiki.run()
    age_all(wiki, -3600)
    assert wiki.run(change_only=True, tag_case="upper") == []
    assert "tags: t\n" in wiki.read("/a.md")
    wiki.run(validate_database=True, tag_case="upper")
    assert "tags: T\n" in wiki.read("/a.md")
    assert "tags: T\n" in wiki.read("/b.md")


def test_cli_tag_case_flag(wiki: Wiki) -> None:
    assert cli([*wiki.args, "--tag-case", "upper", "-q"]) == 0
    assert "tags: T\n" in wiki.read("/a.md")


def test_tag_case_from_config_table(wiki: Wiki) -> None:
    cli(["config", "set", "--in-db", *db_args(wiki), "TAG_CASE=upper"])
    assert cli([*wiki.args, "-q"]) == 0
    assert "tags: T\n" in wiki.read("/a.md")


def test_bad_tag_case_in_config_is_refused(wiki: Wiki) -> None:
    assert (
        cli(["config", "set", "--in-db", *db_args(wiki), "TAG_CASE=shouty"])
        == 1
    )
    assert "TAG_CASE" not in config(wiki)
    assert "tags: t\n" in wiki.read("/a.md")


def test_mind_map_after_run(wiki: Wiki) -> None:
    wiki.run()
    with SQLite(wiki.db) as database:
        edges = {
            (r["source_id"], r["target"], r["link_type"])
            for r in PageDB(database).pull_mind_map()
        }
    assert edges == {("a", "b", "linked"), ("a", "t", "tag"), ("b", "t", "tag")}


# ---------------------------------------------------------------------------
# page type
# ---------------------------------------------------------------------------


def typed(wiki: Wiki, rel: str, kind: str) -> str:
    text = wiki.read(rel).replace("tags: t\n", f"tags: t\ntype: {kind}\n")
    wiki.write(rel, text)
    return text


def mind_map_types(wiki: Wiki) -> set[tuple]:
    with SQLite(wiki.db) as database:
        return {
            (r["source_title"], r["source_type"], r["link_type"])
            + (r["target_title"], r["target_type"])
            for r in PageDB(database).pull_mind_map()
            if r["link_type"] == "linked"
        }


def test_mind_map_shows_page_types(wiki: Wiki) -> None:
    typed(wiki, "/a.md", "note")
    typed(wiki, "/b.md", "Quote")
    wiki.run()
    assert mind_map_types(wiki) == {
        ("Alpha", "note", "linked", "Beta", "quote")
    }


def test_page_type_does_not_rewrite_pages(wiki: Wiki) -> None:
    wiki.run()
    text = typed(wiki, "/a.md", "Note")
    assert wiki.run() == []
    assert wiki.read("/a.md") == text


def test_page_types_setting_allows_custom_type(wiki: Wiki) -> None:
    typed(wiki, "/a.md", "essay")
    cli(["config", "set", "--in-db", *db_args(wiki), "PAGE_TYPES=[essay]"])
    assert cli([*wiki.args, "-q"]) == 0
    assert ("Alpha", "essay", "linked", "Beta", None) in mind_map_types(wiki)


def test_run_options_fields_are_all_recorded(wiki: Wiki) -> None:
    wiki.run()
    recorded = set(config(wiki)["LAST_RUN"]) - {"ROOT_DIR", "SQLITE_DB_PATH"}
    assert recorded == {f.name.upper() for f in dataclasses.fields(RunOptions)}


def test_cli_rejects_old_db_key(wiki: Wiki) -> None:
    assert (
        cli(["config", "set", "--in-db", *db_args(wiki), "SQLLIGHT_DB_PATH=x"])
        == 1
    )


MAP = "/maps/mind-map.md"


def map_graph(wiki: Wiki) -> dict:
    return parse_page(wiki.read(MAP))


def test_no_mind_map_page_unless_set(wiki: Wiki) -> None:
    wiki.run()
    assert not (wiki.root / "maps").exists()


def test_mind_map_page_is_written_and_reported(wiki: Wiki) -> None:
    assert wiki.run(mindmap_page_loc=MAP) == ["/b.md", MAP]
    graph = map_graph(wiki)
    assert {(e["from"], e["to"]) for e in graph["edges"]} == {
        ("a", "b"),
        ("a", "tag:t"),
        ("b", "tag:t"),
    }
    assert wiki.run(mindmap_page_loc=MAP) == []  # unchanged: not rewritten


def test_mind_map_page_dry_run(wiki: Wiki) -> None:
    assert wiki.run(mindmap_page_loc=MAP, dry_run=True) == ["/b.md", MAP]
    assert not (wiki.root / "maps").exists()


def test_mind_map_page_is_not_processed_as_a_page(wiki: Wiki) -> None:
    wiki.write("/a.md", page_text("a", "Alpha", f"[Map]({MAP}) [B](/b.md)\n"))
    wiki.run(mindmap_page_loc=MAP)
    text = wiki.read(MAP)
    assert wiki.run(mindmap_page_loc=MAP, validate_database=True) == []
    assert wiki.read(MAP) == text
    assert "# Backlinks" not in text and text.count("\nid:") == 1
    assert "tag:t" in text and len(wiki.tracker()) == 2


def test_cli_mind_map_from_config_then_deleted(wiki: Wiki) -> None:
    cli(["config", "set", "--in-db", *db_args(wiki), f"MINDMAP_PAGE_LOC={MAP}"])
    assert cli([*wiki.args, "-q"]) == 0
    assert map_graph(wiki)["nodes"]
    cli(["config", "unset", "--in-db", *db_args(wiki), "MINDMAP_PAGE_LOC"])
    wiki.write("/c.md", page_text("c", "Gamma"))
    before = wiki.read(MAP)
    assert cli([*wiki.args, "-q"]) == 0
    assert wiki.read(MAP) == before  # no longer generated (file is kept)


def test_mindmap_page_loc_writes_once(wiki: Wiki) -> None:
    assert cli([*wiki.args, "-q"]) == 0
    assert cli(["mindmap", *wiki.args, "--page-loc", "maps/mind-map.md"]) == 0
    assert map_graph(wiki)["nodes"]


def test_mindmap_rejects_bad_page_loc(wiki: Wiki) -> None:
    assert cli([*wiki.args, "-q"]) == 0
    assert cli(["mindmap", *wiki.args, "--page-loc", "map.txt"]) == 1


def test_cli_prints_wikijs_snippet_without_a_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.chdir(tmp_path)  # no .markdown_linker, no --db
    assert cli(["mindmap", "--snippet"]) == 0
    out = capsys.readouterr().out
    assert "markdown_linker_mind_map" in out and "<script>" in out
    assert list(tmp_path.iterdir()) == []  # no DB created


def test_mind_map_page_carries_edit_dates(wiki: Wiki) -> None:
    text = wiki.read("/a.md").replace(
        "tags: t\n", "tags: t\ndate: 2026-10-11T17:12:13.033Z\n"
    )
    wiki.write("/a.md", text)
    wiki.run(mindmap_page_loc=MAP)
    nodes = {n["id"]: n for n in map_graph(wiki)["nodes"]}
    assert nodes["a"]["updated"] == "2026-10-11T17:12:13.033Z"
    # /b.md gained a backlink, so it was rewritten and re-dated to "now".
    assert nodes["b"]["updated"] == STAMP
    assert nodes["tag:t"]["updated"] == STAMP  # newest of /a.md and /b.md


# The clock is frozen in tests/conftest.py.
STAMP = "2026-12-27T15:04:05.123Z"


def test_rewritten_page_gets_new_date_unchanged_page_keeps_old(
    wiki: Wiki,
) -> None:
    old = "date: 2020-01-01T00:00:00.000Z\n"
    for rel in ("/a.md", "/b.md"):
        wiki.write(rel, wiki.read(rel).replace("tags: t\n", "tags: t\n" + old))
    assert wiki.run() == ["/b.md"]
    assert f"\ndate: {STAMP}\n" in wiki.read("/b.md")
    assert old in wiki.read("/a.md")
    assert wiki.tracker()["b"]["edit_date"] == STAMP
    assert wiki.tracker()["a"]["edit_date"] == "2020-01-01T00:00:00.000Z"
    assert wiki.run() == []  # nothing rewritten, nothing re-dated


def test_locked_page_keeps_its_date(wiki: Wiki) -> None:
    locked = wiki.read("/b.md").replace("lock: false", "lock: true")
    wiki.write("/b.md", locked)
    wiki.run()
    assert wiki.read("/b.md") == locked


def test_real_clock_is_utc(monkeypatch: pytest.MonkeyPatch) -> None:
    import markdown_linker.pipeline.run

    monkeypatch.undo()  # drop the frozen clock from conftest.py
    assert markdown_linker.pipeline.run._now().utcoffset().total_seconds() == 0
