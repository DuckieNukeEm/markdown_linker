"""mdpage search and mdpage link."""

from pathlib import Path

import pytest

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


@pytest.fixture
def wiki(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "wiki"
    write(root, "SlipBox/luck.md", "Luck in Life", "chance", "Skill matters.\n")
    write(
        root,
        "SlipBox/bets.md",
        "Thinking in Bets",
        "luck, decisions",
        "Odds.\n",
    )
    write(root, "Books/odds.md", "Odds and Ends", "", "Pure LUCK here.\n")
    write(
        root,
        "Books/only_backlinked.md",
        "Unrelated",
        "",
        "Nothing.\n\n" "# Backlinks\n\n- [Luck in Life](/SlipBox/luck.md)\n",
    )
    write(root, ".git/hidden.md", "Luck hidden", "", "luck\n")
    return root


def search(capsys, *args: str) -> tuple[int, list[str]]:
    code = main(["search", *args])
    return code, capsys.readouterr().out.splitlines()


LUCK = "[Luck in Life](/SlipBox/luck.md)"
BETS = "[Thinking in Bets](/SlipBox/bets.md)"
ODDS = "[Odds and Ends](/Books/odds.md)"


# ---------------------------------------------------------------------------
# search
# ---------------------------------------------------------------------------


def test_search_all_fields_by_default_sorted_by_title(
    wiki: Path, capsys
) -> None:
    assert search(capsys, str(wiki), "luck") == (0, [LUCK, ODDS, BETS])


@pytest.mark.parametrize(
    "flags, expected",
    [
        (["-t"], [LUCK]),
        (["-g"], [BETS]),
        (["-b"], [ODDS]),
        (["-t", "-g"], [LUCK, BETS]),
        (["-a", "-t"], [LUCK, ODDS, BETS]),
    ],
)
def test_search_fields(wiki: Path, capsys, flags: list, expected: list) -> None:
    assert search(capsys, str(wiki), "luck", *flags) == (0, expected)


def test_search_needs_every_term_in_any_field(wiki: Path, capsys) -> None:
    # "luck" is in the title, "skill" only in the body: still a match.
    assert search(capsys, str(wiki), "LUCK", "skill") == (0, [LUCK])
    assert search(capsys, str(wiki), "luck", "skill", "-t") == (1, [])


def test_search_ignores_backlinks_section_and_hidden_folders(
    wiki: Path, capsys
) -> None:
    _, lines = search(capsys, str(wiki), "luck")
    assert not any(
        "only_backlinked" in line or "hidden" in line for line in lines
    )


def test_search_no_match_exit_1(wiki: Path, capsys) -> None:
    assert search(capsys, str(wiki), "zebra") == (1, [])


def test_search_skips_bad_front_matter_with_warning(
    wiki: Path, capsys, caplog: pytest.LogCaptureFixture
) -> None:
    (wiki / "bad.md").write_text("---\nid:x: y: z\n---\nluck\n")
    assert search(capsys, str(wiki), "luck")[0] == 0
    assert "/bad.md" in caplog.text and "skipping" in caplog.text


def test_search_subfolder_uses_dotfile_root(wiki: Path, capsys) -> None:
    (wiki / ".backlinks").write_text("SQLITE_DB_PATH: w.db\n")
    assert search(capsys, str(wiki / "SlipBox"), "luck", "-t") == (0, [LUCK])


def test_search_root_flag(wiki: Path, capsys) -> None:
    code, lines = search(
        capsys,
        str(wiki / "SlipBox"),
        "luck",
        "-t",
        "--root",
        str(wiki / "SlipBox"),
    )
    assert (code, lines) == (0, ["[Luck in Life](/luck.md)"])


# ---------------------------------------------------------------------------
# link
# ---------------------------------------------------------------------------


def link(capsys, *args: str) -> tuple[int, str, str]:
    code = main(["link", *args])
    out = capsys.readouterr()
    return code, out.out, out.err


def test_link_uses_title_and_dotfile_root(wiki: Path, capsys) -> None:
    (wiki / ".backlinks").write_text("SQLITE_DB_PATH: w.db\n")
    assert link(capsys, str(wiki / "SlipBox" / "luck.md")) == (
        0,
        LUCK + "\n",
        "",
    )


def test_link_falls_back_to_file_name(wiki: Path, capsys) -> None:
    (wiki / "plain.md").write_text("No front matter.\n")
    code, out, _ = link(capsys, str(wiki / "plain.md"), "--root", str(wiki))
    assert (code, out) == (0, "[plain](/plain.md)\n")


def test_link_wraps_paths_with_spaces(wiki: Path, capsys) -> None:
    write(wiki, "My Notes/a b.md", "Spaced")
    code, out, _ = link(
        capsys, str(wiki / "My Notes" / "a b.md"), "--root", str(wiki)
    )
    assert out == "[Spaced](</My Notes/a b.md>)\n"


def test_link_without_root_is_an_error(wiki: Path, capsys) -> None:
    code, out, err = link(capsys, str(wiki / "SlipBox" / "luck.md"))
    assert (code, out) == (1, "")
    assert "--root" in err


@pytest.mark.parametrize("name", ["outside.md", "notes.txt", "missing.md"])
def test_link_rejects_bad_files(wiki: Path, capsys, name: str) -> None:
    target = wiki.parent / name if name == "outside.md" else wiki / name
    if name != "missing.md":
        target.write_text("x\n")
    code, out, err = link(capsys, str(target), "--root", str(wiki))
    assert (code, out) == (1, "")
    assert err


def test_mdpage_alone_prints_usage(capsys) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main([])
    assert exit_info.value.code == 2
    assert "new" in capsys.readouterr().err
