"""Phase 2: subcommands, config get/set/unset/show, unknown keys,
EXTRA_PAGE_TYPES, TYPE_CHECK, and file paths for FILES / --deleted."""

from pathlib import Path

import pytest
import yaml

from markdown_linker.config.settings import SettingsError, resolve
from markdown_linker.main import cli
from markdown_linker.sql import PageDB, SQLite


def page(uid: str, title: str, body: str = "", extra: str = "") -> str:
    return (
        f"---\nid: {uid}\ntitle: {title}\ntags: t\n{extra}"
        f"backlink: true\nlock: false\n---\n{body}"
    )


@pytest.fixture
def wiki(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """tmp_path/.markdown_linker -> wiki.db, ROOT_DIR wiki; /a.md links /b.md."""
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "wiki"
    (root / "notes").mkdir(parents=True)
    (root / "a.md").write_text(page("a", "Alpha", "See [Beta](/b.md).\n"))
    (root / "b.md").write_text(page("b", "Beta", "Just text.\n"))
    dotfile(tmp_path, "")
    return root


def dotfile(folder: Path, extra: str) -> Path:
    path = folder / ".markdown_linker"
    path.write_text("SQLITE_DB_PATH: wiki.db\nROOT_DIR: wiki\n" + extra)
    return path


def read_dotfile(wiki: Path) -> dict:
    return yaml.safe_load((wiki.parent / ".markdown_linker").read_text())


def db_config(wiki: Path) -> dict:
    with SQLite(wiki.parent / "wiki.db") as database:
        stored = PageDB(database).load_config()
    return {k: v for k, v in stored.items() if k not in ("LAST_RUN",)}


# ---------------------------------------------------------------------------
# run: bare call, the run subcommand, removed flags
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("argv", [["-q"], ["run", "-q"]])
def test_bare_call_and_run_subcommand_both_run(wiki: Path, argv) -> None:
    assert cli(argv) == 0
    assert "- [Alpha](/a.md)" in (wiki / "b.md").read_text()


@pytest.mark.parametrize(
    "argv, hint",
    [
        (["--config", "TAG_CASE=lower"], "config set"),
        (["--del-config", "TAG_CASE"], "config unset"),
        (["--wikijs-snippet"], "mindmap --snippet"),
        (["--MINDMAP_PAGE_LOC", "m.md"], "mindmap --page-loc"),
        (["--mindmap-page-loc", "m.md"], "mindmap --page-loc"),
        (["snippet"], "mindmap --snippet"),
        (["export", "--format", "dot"], "mindmap --export"),
        (["--ignore-type-check"], "--no-type-check"),
        (["--no-ignore-type-check"], "--type-check"),
        (["run", "--config=TAG_CASE=lower"], "config set"),
    ],
)
def test_removed_flags_exit_2_and_name_the_new_command(
    wiki: Path, caplog: pytest.LogCaptureFixture, argv, hint: str
) -> None:
    before = (wiki / "b.md").read_text()
    assert cli(argv) == 2
    assert hint in caplog.text
    assert (wiki / "b.md").read_text() == before
    assert not (wiki.parent / "wiki.db").exists()


def test_mindmap_snippet_needs_no_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.chdir(tmp_path)
    assert cli(["mindmap", "--snippet"]) == 0
    out = capsys.readouterr().out
    assert "markdown_linker_mind_map" in out and "<script>" in out
    assert list(tmp_path.iterdir()) == []


# ---------------------------------------------------------------------------
# config set / unset: .markdown_linker by default, --in-db for the table
# ---------------------------------------------------------------------------


def test_config_set_writes_dotfile_not_db(wiki: Path) -> None:
    assert cli(["config", "set", "TAG_CASE=lower", "CHANGE_ONLY=true"]) == 0
    assert read_dotfile(wiki) == {
        "SQLITE_DB_PATH": "wiki.db",
        "ROOT_DIR": "wiki",
        "TAG_CASE": "lower",
        "CHANGE_ONLY": True,
    }
    assert not (wiki.parent / "wiki.db").exists()


def test_config_set_in_db_writes_table_not_dotfile(wiki: Path) -> None:
    assert cli(["config", "set", "--in-db", "TAG_CASE=lower"]) == 0
    assert db_config(wiki) == {"TAG_CASE": "lower"}
    assert "TAG_CASE" not in read_dotfile(wiki)


def test_config_set_creates_dotfile_with_db_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    assert cli(["config", "set", "SQLITE_DB_PATH=x.db", "TAG_CASE=upper"]) == 0
    assert yaml.safe_load((tmp_path / ".markdown_linker").read_text()) == {
        "SQLITE_DB_PATH": "x.db",
        "TAG_CASE": "upper",
    }


def test_config_set_without_dotfile_needs_db_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog
) -> None:
    monkeypatch.chdir(tmp_path)
    assert cli(["config", "set", "TAG_CASE=upper"]) == 1
    assert "SQLITE_DB_PATH" in caplog.text
    assert not (tmp_path / ".markdown_linker").exists()


@pytest.mark.parametrize("in_db", [[], ["--in-db"]])
def test_config_set_bad_value_stores_nothing(
    wiki: Path, caplog: pytest.LogCaptureFixture, in_db
) -> None:
    before = (wiki.parent / ".markdown_linker").read_text()
    assert cli(["config", "set", *in_db, "TAG_CASE=lower", "TAG_CASE=x"]) == 1
    assert "TAG_CASE must be one of" in caplog.text
    assert (wiki.parent / ".markdown_linker").read_text() == before
    assert not (wiki.parent / "wiki.db").exists()


@pytest.mark.parametrize("in_db", [[], ["--in-db"]])
def test_config_set_unknown_key_suggests_closest(
    wiki: Path, caplog: pytest.LogCaptureFixture, in_db
) -> None:
    assert cli(["config", "set", *in_db, "TAG_CAES=lower"]) == 1
    assert "unknown key 'TAG_CAES'" in caplog.text
    assert "did you mean TAG_CASE" in caplog.text


@pytest.mark.parametrize("key", ["SQLITE_DB_PATH", "LAST_UPDATE", "LAST_RUN"])
def test_config_set_in_db_rejects_reserved_keys(wiki: Path, key: str) -> None:
    assert cli(["config", "set", "--in-db", f"{key}=x"]) == 1
    assert not (wiki.parent / "wiki.db").exists()


def test_config_set_rejects_bad_assignment(wiki: Path) -> None:
    assert cli(["config", "set", "novalue"]) == 1


def test_config_set_warns_comments_are_dropped(
    wiki: Path, caplog: pytest.LogCaptureFixture
) -> None:
    dotfile(wiki.parent, "# keep me\n")
    assert cli(["config", "set", "TAG_CASE=lower"]) == 0
    assert "comments" in caplog.text


def test_config_unset_dotfile_and_db(wiki: Path) -> None:
    cli(["config", "set", "TAG_CASE=lower", "CHANGE_ONLY=true"])
    cli(["config", "set", "--in-db", "TAG_CASE=upper", "DEFAULT_TYPE=note"])
    assert cli(["config", "unset", "TAG_CASE", "NOT_A_KEY"]) == 1
    assert cli(["config", "unset", "TAG_CASE"]) == 0
    assert "TAG_CASE" not in read_dotfile(wiki)
    assert read_dotfile(wiki)["CHANGE_ONLY"] is True
    assert cli(["config", "unset", "--in-db", "TAG_CASE", "DEFAULT_TYPE"]) == 0
    assert db_config(wiki) == {}


def test_config_unset_cannot_drop_db_path(wiki: Path) -> None:
    assert cli(["config", "unset", "SQLITE_DB_PATH"]) == 1
    assert read_dotfile(wiki)["SQLITE_DB_PATH"] == "wiki.db"


# ---------------------------------------------------------------------------
# config get / show
# ---------------------------------------------------------------------------


def test_config_get_prints_resolved_value(wiki: Path, capsys) -> None:
    cli(["config", "set", "--in-db", "PAGE_TYPES=[note, essay]"])
    capsys.readouterr()
    assert cli(["config", "get", "PAGE_TYPES"]) == 0
    assert capsys.readouterr().out == '["note", "essay"]\n'
    assert cli(["config", "get", "NOPE"]) == 1


def test_config_show_lists_every_key_with_its_source(
    wiki: Path, capsys
) -> None:
    dotfile(wiki.parent, "TAG_CASE: lower\n")
    cli(["config", "set", "--in-db", "TAG_CASE=upper", "DEFAULT_TYPE=note"])
    capsys.readouterr()
    assert cli(["config", "show"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert 'TAG_CASE = "lower"  (from .markdown_linker)' in lines
    assert 'DEFAULT_TYPE = "note"  (from database)' in lines
    assert "CHANGE_ONLY = false  (from default)" in lines
    db = str((wiki.parent / "wiki.db").resolve())
    assert f'SQLITE_DB_PATH = "{db}"  (from .markdown_linker)' in lines
    assert any(line.startswith("TYPE_CHECK = ") for line in lines)


def test_config_show_db_flag_is_the_source(wiki: Path, capsys) -> None:
    other = wiki.parent / "other.db"
    assert cli(["config", "show", "--db", str(other)]) == 0
    assert f'SQLITE_DB_PATH = "{other}"  (from flag)' in (
        capsys.readouterr().out.splitlines()
    )


# ---------------------------------------------------------------------------
# unknown and replaced keys
# ---------------------------------------------------------------------------


def test_unknown_key_in_dotfile_stops_the_run(
    wiki: Path, caplog: pytest.LogCaptureFixture
) -> None:
    dotfile(wiki.parent, "PAGE_TYPE: [note]\n")
    assert cli(["-q"]) == 1
    assert "unknown key 'PAGE_TYPE'" in caplog.text
    assert "did you mean PAGE_TYPES" in caplog.text


def test_unknown_key_in_db_stops_the_run(
    wiki: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with SQLite(wiki.parent / "wiki.db") as database:
        page_db = PageDB(database)
        page_db.save_config({"SOM_VAR": "x"})
        page_db.commit()
    assert cli(["-q"]) == 1
    assert "unknown key 'SOM_VAR'. Valid keys:" in caplog.text
    assert "config unset --in-db SOM_VAR" in caplog.text


def test_ignore_type_check_key_names_its_replacement(
    wiki: Path, caplog: pytest.LogCaptureFixture
) -> None:
    dotfile(wiki.parent, "IGNORE_TYPE_CHECK: true\n")
    assert cli(["-q"]) == 1
    assert "IGNORE_TYPE_CHECK was replaced by TYPE_CHECK" in caplog.text


def test_resolve_rejects_unknown_key() -> None:
    with pytest.raises(SettingsError, match="unknown key 'X'"):
        resolve({}, {"X": 1}, {})


# ---------------------------------------------------------------------------
# EXTRA_PAGE_TYPES, TYPE_CHECK
# ---------------------------------------------------------------------------


def test_extra_page_types_add_to_page_types() -> None:
    merged = resolve({}, {"EXTRA_PAGE_TYPES": ["Essay", "note"]}, {})
    assert merged["PAGE_TYPES"][-1] == "essay"
    assert merged["PAGE_TYPES"].count("note") == 1


def test_extra_page_types_must_be_list_of_names() -> None:
    with pytest.raises(SettingsError, match="EXTRA_PAGE_TYPES"):
        resolve({}, {"EXTRA_PAGE_TYPES": {"a": 1}}, {})


def test_type_check_must_be_bool() -> None:
    with pytest.raises(SettingsError, match="TYPE_CHECK"):
        resolve({}, {"TYPE_CHECK": "yes"}, {})


def test_type_check_off_by_default(wiki: Path) -> None:
    assert cli(["-q"]) == 0
    assert "type:" not in (wiki / "a.md").read_text()


def test_type_check_flag_requires_types(wiki: Path) -> None:
    assert cli(["--type-check", "-q"]) == 3  # no terminal in pytest
    dotfile(wiki.parent, "TYPE_CHECK: true\n")
    assert cli(["-q"]) == 3
    assert cli(["--no-type-check", "-q"]) == 0


def test_default_type_applies_without_type_check(wiki: Path) -> None:
    assert cli(["--default-type", "note", "-q"]) == 0
    assert "type: note" in (wiki / "a.md").read_text()


def test_extra_page_type_usable_as_default(wiki: Path) -> None:
    dotfile(wiki.parent, "EXTRA_PAGE_TYPES: [essay]\nDEFAULT_TYPE: essay\n")
    assert cli(["-q"]) == 0
    assert "type: essay" in (wiki / "a.md").read_text()


# ---------------------------------------------------------------------------
# FILES and --deleted take file paths or wiki paths
# ---------------------------------------------------------------------------


def test_files_as_path_from_cwd_outside_root(
    wiki: Path, monkeypatch: pytest.MonkeyPatch, caplog
) -> None:
    (wiki / "notes" / "c.md").write_text(page("c", "Gamma", "[A](/a.md)\n"))
    cli(["-q"])
    (wiki / "notes" / "c.md").write_text(page("c", "Gamma", "No link.\n"))
    # cwd is wiki's parent: "wiki/notes/c.md" is a file path, not /wiki/...
    assert cli(["wiki/notes/c.md", "-q"]) == 0
    assert "[Gamma]" not in (wiki / "a.md").read_text()


def test_files_as_wiki_path_still_work(wiki: Path) -> None:
    cli(["-q"])
    (wiki / "notes" / "c.md").write_text(page("c", "Gamma", "[A](/a.md)\n"))
    assert cli(["/notes/c.md", "-q"]) == 0
    assert "- [Gamma](/notes/c.md)" in (wiki / "a.md").read_text()


def test_deleted_as_file_path(wiki: Path) -> None:
    (wiki / "notes" / "c.md").write_text(page("c", "Gamma", "[A](/a.md)\n"))
    cli(["-q"])
    assert "- [Gamma](/notes/c.md)" in (wiki / "a.md").read_text()
    (wiki / "notes" / "c.md").unlink()
    assert cli(["/a.md", "--deleted", "wiki/notes/c.md", "-q"]) == 0
    assert "[Gamma]" not in (wiki / "a.md").read_text()
