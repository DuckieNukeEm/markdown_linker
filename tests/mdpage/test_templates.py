"""mdpage new: TEMPLATES_DIR, placeholders, and DEFAULT_TYPE."""

from pathlib import Path

import pytest

from mdpage.cli import main


@pytest.fixture
def wiki(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EDITOR", "true")
    (tmp_path / "templates").mkdir()
    return tmp_path


def dotfile(wiki: Path, extra: str = "") -> None:
    (wiki / ".markdown_linker").write_text(
        "SQLITE_DB_PATH: w.db\nTEMPLATES_DIR: templates\n" + extra
    )


def new(wiki: Path, *args: str) -> str:
    assert main(["new", str(wiki / "p.md"), "-N", *args]) == 0
    text = (wiki / "p.md").read_text()
    return text.split("\n---\n", 1)[1]  # the body


def test_type_template_in_templates_dir_wins(wiki: Path) -> None:
    dotfile(wiki)
    (wiki / "templates" / "quote.md").write_text("mine {header}\n")
    assert new(wiki, "--type", "quote", "--title", "T") == "\nmine # T\n"


def test_default_template_in_templates_dir(wiki: Path) -> None:
    dotfile(wiki)
    (wiki / "templates" / "default.md").write_text("my default\n")
    assert new(wiki, "--type", "note") == "\nmy default\n"
    # a packaged type template still beats your default.md
    assert "<citation" in new(wiki, "--type", "quote", "--force")


def test_falls_back_to_packaged_templates(wiki: Path) -> None:
    dotfile(wiki)
    assert new(wiki, "--title", "T") == "\n# T\n"


def test_every_placeholder(wiki: Path) -> None:
    dotfile(wiki)
    (wiki / "templates" / "quote.md").write_text(
        "{header}|{title}|{tags}|{type}|{date}|{citation}|{unknown}\n"
    )
    body = new(wiki, "--type", "quote", "--title", "Luck", "--tags", "a", "b")
    header, title, tags, kind, date, citation, unknown = body.strip().split("|")
    assert (header, title, tags, kind, citation, unknown) == (
        "# Luck",
        "Luck",
        "a, b",
        "quote",
        "AMA",
        "{unknown}",
    )
    assert len(date) == 10 and date[4] == "-"  # YYYY-MM-DD


def test_empty_placeholders(wiki: Path) -> None:
    dotfile(wiki)
    (wiki / "templates" / "default.md").write_text(
        "[{title}][{tags}][{type}]\n"
    )
    assert new(wiki) == "\n[][][]\n"


def test_templates_dir_is_relative_to_dotfile(
    wiki: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dotfile(wiki)
    (wiki / "templates" / "default.md").write_text("from dotfile folder\n")
    (wiki / "sub").mkdir()
    monkeypatch.chdir(wiki / "sub")
    assert new(wiki) == "\nfrom dotfile folder\n"


def test_missing_templates_dir_is_an_error(wiki: Path, capsys) -> None:
    (wiki / ".markdown_linker").write_text(
        "SQLITE_DB_PATH: w.db\nTEMPLATES_DIR: nope\n"
    )
    assert main(["new", str(wiki / "p.md"), "-N"]) == 1
    assert "TEMPLATES_DIR" in capsys.readouterr().err
    assert not (wiki / "p.md").exists()


def test_type_defaults_to_default_type(wiki: Path) -> None:
    dotfile(wiki, "DEFAULT_TYPE: recipe\n")
    new(wiki, "--title", "Soup")
    assert "\ntype: recipe\n" in (wiki / "p.md").read_text()
    assert "## Ingredients" in (wiki / "p.md").read_text()


def test_explicit_type_beats_default_type(wiki: Path) -> None:
    dotfile(wiki, "DEFAULT_TYPE: recipe\n")
    new(wiki, "--type", "note")
    assert "\ntype: note\n" in (wiki / "p.md").read_text()


def test_extra_page_types_are_allowed(wiki: Path) -> None:
    dotfile(wiki, "EXTRA_PAGE_TYPES: [essay]\n")
    new(wiki, "--type", "essay")
    assert "\ntype: essay\n" in (wiki / "p.md").read_text()


def test_page_types_replace_the_defaults_like_a_run(wiki: Path, capsys) -> None:
    dotfile(wiki, "PAGE_TYPES: [essay]\n")
    assert main(["new", str(wiki / "p.md"), "-N", "--type", "note"]) == 1
    assert "allowed: essay" in capsys.readouterr().err


def test_default_type_from_database(wiki: Path) -> None:
    from markdown_linker.main import cli

    dotfile(wiki)
    assert cli(["config", "set", "--in-db", "DEFAULT_TYPE=idea"]) == 0
    new(wiki)
    assert "\ntype: idea\n" in (wiki / "p.md").read_text()


def test_bad_settings_are_an_error(wiki: Path, capsys) -> None:
    dotfile(wiki, "TAG_CASE: shouty\n")
    assert main(["new", str(wiki / "p.md"), "-N"]) == 1
    assert "TAG_CASE" in capsys.readouterr().err
