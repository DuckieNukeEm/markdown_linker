"""mdpage search: title and tags from the markdown_linker database, body from files."""

import json
from pathlib import Path

import pytest

from markdown_linker.generated.mind_map import build_graph, render_page
from markdown_linker.main import RunOptions, run
from mdpage.cli import main


def write(
    root: Path, rel: str, title: str, tags: str = "", body: str = ""
) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"---\ntitle: {title}\ntags: {tags}\nid: {path.stem}\n"
        f"backlink: true\nlock: false\n---\n{body}",
        encoding="utf-8",
    )
    return path


class Wiki:
    def __init__(self, tmp_path: Path) -> None:
        self.base = tmp_path
        self.root = tmp_path / "wiki"
        self.db = tmp_path / "wiki.db"
        (tmp_path / ".markdown_linker").write_text(
            "SQLITE_DB_PATH: wiki.db\nROOT_DIR: wiki\n", encoding="utf-8"
        )

    def index(self) -> None:
        """Fill the database the way a real markdown_linker run does."""
        options = RunOptions(validate_database=True)
        run(str(self.root), str(self.db), options)


@pytest.fixture
def wiki(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Wiki:
    monkeypatch.chdir(tmp_path)
    w = Wiki(tmp_path)
    write(
        w.root, "SlipBox/luck.md", "Luck in Life", "chance", "Skill matters.\n"
    )
    write(w.root, "SlipBox/bets.md", "Thinking in Bets", "luck, decisions")
    write(w.root, "Books/odds.md", "Odds and Ends", "", "Pure LUCK here.\n")
    write(w.root, ".git/hidden.md", "Luck hidden", "", "luck\n")
    w.index()
    return w


def search(capsys, *args: str) -> tuple[int, list[str]]:
    code = main(["search", *args])
    return code, capsys.readouterr().out.splitlines()


LUCK = "[Luck in Life](/SlipBox/luck.md)"
BETS = "[Thinking in Bets](/SlipBox/bets.md)"
ODDS = "[Odds and Ends](/Books/odds.md)"


# ---------------------------------------------------------------------------
# which fields
# ---------------------------------------------------------------------------


def test_default_is_title_and_tags_only(wiki: Wiki, capsys) -> None:
    assert search(capsys, "wiki", "luck") == (0, [LUCK, BETS])


@pytest.mark.parametrize(
    "flags, expected",
    [
        (["-t"], [LUCK]),
        (["-g"], [BETS]),
        (["-t", "-g"], [LUCK, BETS]),
        (["-b"], [ODDS]),
        (["-a"], [LUCK, ODDS, BETS]),
        (["-a", "-t"], [LUCK, ODDS, BETS]),
        (["-t", "-b"], [LUCK, ODDS]),
    ],
)
def test_field_flags(wiki: Wiki, capsys, flags: list, expected: list) -> None:
    assert search(capsys, "wiki", "luck", *flags) == (0, expected)


def test_every_term_must_match_in_some_chosen_field(wiki: Wiki, capsys) -> None:
    # "luck" is in the title (database), "skill" only in the body (file).
    assert search(capsys, "wiki", "LUCK", "skill") == (1, [])
    assert search(capsys, "wiki", "LUCK", "skill", "-a") == (0, [LUCK])


def test_no_match_exit_1(wiki: Wiki, capsys) -> None:
    assert search(capsys, "wiki", "zebra", "-a") == (1, [])


# ---------------------------------------------------------------------------
# where the data comes from
# ---------------------------------------------------------------------------


def test_title_and_tags_come_from_the_database(wiki: Wiki, capsys) -> None:
    luck = wiki.root / "SlipBox" / "luck.md"
    luck.write_text(luck.read_text().replace("Luck in Life", "Fortune"))
    assert search(capsys, "wiki", "fortune") == (1, [])  # not indexed yet
    assert search(capsys, "wiki", "luck", "-t") == (0, [LUCK])  # stale title
    wiki.index()
    assert search(capsys, "wiki", "fortune") == (
        0,
        ["[Fortune](/SlipBox/luck.md)"],
    )


def test_body_comes_from_the_files(wiki: Wiki, capsys) -> None:
    write(wiki.root, "SlipBox/new.md", "Brand new", "", "A zebra.\n")
    assert search(capsys, "wiki", "zebra", "-b") == (
        0,
        ["[Brand new](/SlipBox/new.md)"],
    )
    assert search(capsys, "wiki", "brand") == (1, [])  # not in the DB yet


def test_body_skips_backlinks_section_and_hidden_folders(
    wiki: Wiki, capsys
) -> None:
    write(
        wiki.root,
        "Books/listed.md",
        "Unrelated",
        "",
        "Nothing.\n\n# Backlinks\n\n- [Luck in Life](/SlipBox/luck.md)\n",
    )
    _, lines = search(capsys, "wiki", "luck", "-b")
    assert lines == [ODDS]


def test_search_never_writes_the_database(wiki: Wiki, capsys) -> None:
    before = (wiki.db.read_bytes(), wiki.db.stat().st_mtime_ns)
    search(capsys, "wiki", "luck", "-a")
    assert (wiki.db.read_bytes(), wiki.db.stat().st_mtime_ns) == before


# ---------------------------------------------------------------------------
# scope
# ---------------------------------------------------------------------------


def test_subfolder_limits_database_rows(wiki: Wiki, capsys) -> None:
    assert search(capsys, "wiki/SlipBox", "luck") == (0, [LUCK, BETS])
    assert search(capsys, "wiki/Books", "luck") == (1, [])


@pytest.mark.parametrize("folder, other", [("a_b", "axb"), ("100%", "100x")])
def test_folder_names_are_not_wildcards(
    wiki: Wiki, capsys, folder: str, other: str
) -> None:
    write(wiki.root, f"{folder}/p.md", "Luck one")
    write(wiki.root, f"{other}/q.md", "Luck two")
    wiki.index()
    _, lines = search(capsys, f"wiki/{folder}", "luck")
    assert lines == [f"[Luck one](/{folder}/p.md)"]


# ---------------------------------------------------------------------------
# finding the database
# ---------------------------------------------------------------------------


def test_no_database_configured_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.chdir(tmp_path)
    write(tmp_path / "w", "a.md", "Luck", "", "luck\n")
    assert main(["search", "w", "luck"]) == 1
    assert "no database: pass --db" in capsys.readouterr().err
    assert main(["search", "w", "luck", "-b"]) == 0  # body needs no DB
    assert capsys.readouterr().out == "[Luck](/a.md)\n"


def test_missing_database_file_is_an_error_and_not_created(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".markdown_linker").write_text("SQLITE_DB_PATH: gone.db\n")
    assert main(["search", ".", "luck"]) == 1
    assert "run markdown_linker first" in capsys.readouterr().err
    assert not (tmp_path / "gone.db").exists()


def test_db_flag_overrides_dotfile(wiki: Wiki, capsys) -> None:
    (wiki.base / ".markdown_linker").write_text(
        "SQLITE_DB_PATH: gone.db\nROOT_DIR: wiki\n"
    )
    assert search(capsys, "wiki", "luck", "--db", str(wiki.db)) == (
        0,
        [LUCK, BETS],
    )


# ---------------------------------------------------------------------------
# pages to skip
# ---------------------------------------------------------------------------


def test_leftover_mind_map_page_is_skipped(wiki: Wiki, capsys) -> None:
    graph = build_graph(
        [
            {
                "unique_id": "x",
                "file_path": "/x.md",
                "title": "Luck",
                "type": None,
            }
        ],
        [],
    )
    (wiki.root / "Mind_Map.md").write_text(render_page(graph), encoding="utf-8")
    wiki.index()  # tracked as a locked page titled "Mind Map"
    _, by_title = search(capsys, "wiki", "mind")
    _, by_body = search(capsys, "wiki", "luck", "-b")
    assert by_title == [] and not any("Mind_Map" in x for x in by_body)


def test_bad_front_matter_is_skipped_with_warning_in_body_search(
    wiki: Wiki, capsys, caplog: pytest.LogCaptureFixture
) -> None:
    (wiki.root / "bad.md").write_text("---\nid:x: y: z\n---\nluck\n")
    assert search(capsys, "wiki", "luck", "-b")[0] == 0
    assert "/bad.md" in caplog.text and "skipping" in caplog.text


# ---------------------------------------------------------------------------
# machine-readable output
# ---------------------------------------------------------------------------


def test_paths_output(wiki: Wiki, capsys) -> None:
    assert search(capsys, "wiki", "luck", "--paths") == (
        0,
        ["/SlipBox/luck.md", "/SlipBox/bets.md"],
    )


def test_json_output(wiki: Wiki, capsys) -> None:
    assert main(["search", "wiki", "luck", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == [
        {"title": "Luck in Life", "path": "/SlipBox/luck.md"},
        {"title": "Thinking in Bets", "path": "/SlipBox/bets.md"},
    ]


def test_json_no_match_is_empty_list_and_exit_1(wiki: Wiki, capsys) -> None:
    assert main(["search", "wiki", "zebra", "--json"]) == 1
    assert json.loads(capsys.readouterr().out) == []


def test_json_and_paths_are_exclusive(wiki: Wiki) -> None:
    with pytest.raises(SystemExit):
        main(["search", "wiki", "luck", "--json", "--paths"])


# ---------------------------------------------------------------------------
# LOCATION is optional
# ---------------------------------------------------------------------------


def test_location_defaults_to_root_dir(wiki: Wiki, capsys) -> None:
    assert search(capsys, "luck") == search(capsys, "wiki", "luck")
    assert search(capsys, "luck")[0] == 0


def test_first_word_is_location_only_if_a_folder(wiki: Wiki, capsys) -> None:
    code, out = search(capsys, "life", "luck")  # no folder "life": two terms
    assert (code, out) == (0, [LUCK])


def test_folder_location_still_limits(wiki: Wiki, capsys) -> None:
    assert search(capsys, "wiki/Books", "luck") == (1, [])
    assert set(search(capsys, "wiki/SlipBox", "luck")[1]) == {
        "[Thinking in Bets](/SlipBox/bets.md)",
        LUCK,
    }


def test_single_word_that_is_a_folder_is_a_term(
    wiki: Wiki, capsys, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(wiki.root)
    code, out = search(capsys, "SlipBox")  # no terms left: it's the term
    assert code == 1


def test_no_location_and_no_root_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.chdir(tmp_path)
    assert main(["search", "luck"]) == 1
    assert "--root" in capsys.readouterr().err
