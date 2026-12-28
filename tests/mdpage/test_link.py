"""mdpage link."""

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


LUCK = "[Luck in Life](/SlipBox/luck.md)"


# ---------------------------------------------------------------------------
# link
# ---------------------------------------------------------------------------


def link(capsys, *args: str) -> tuple[int, str, str]:
    code = main(["link", *args])
    out = capsys.readouterr()
    return code, out.out, out.err


def test_link_uses_title_and_dotfile_root(wiki: Path, capsys) -> None:
    (wiki / ".markdown_linker").write_text("SQLITE_DB_PATH: w.db\n")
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


@pytest.mark.parametrize("arg", ["/SlipBox/luck.md", "SlipBox/luck.md"])
def test_link_takes_a_wiki_path(wiki: Path, capsys, arg: str) -> None:
    # cwd is wiki's parent, so "SlipBox/luck.md" is no file from here
    assert link(capsys, arg, "--root", str(wiki)) == (0, LUCK + "\n", "")


def test_link_wiki_path_must_exist(wiki: Path, capsys) -> None:
    code, _, err = link(capsys, "/SlipBox/nope.md", "--root", str(wiki))
    assert code == 1 and "does not exist" in err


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
