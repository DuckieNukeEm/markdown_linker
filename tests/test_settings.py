"""Settings: the .markdown_linker file, KEY=VALUE parsing and precedence."""

from pathlib import Path

import pytest

from markdown_linker.settings import (
    DB_KEY,
    DEFAULTS,
    SettingsError,
    check_not_reserved,
    find_dotfile,
    load_dotfile,
    parse_assignments,
    resolve,
)


def write_dotfile(folder: Path, text: str) -> Path:
    path = folder / ".markdown_linker"
    path.write_text(text, encoding="utf-8")
    return path


def test_find_dotfile_walks_up(tmp_path: Path) -> None:
    dotfile = write_dotfile(tmp_path, f"{DB_KEY}: x.db\n")
    deep = tmp_path / "a" / "b"
    deep.mkdir(parents=True)
    assert find_dotfile(deep) == dotfile


def test_find_dotfile_prefers_nearest(tmp_path: Path) -> None:
    write_dotfile(tmp_path, f"{DB_KEY}: outer.db\n")
    inner = tmp_path / "inner"
    inner.mkdir()
    nearest = write_dotfile(inner, f"{DB_KEY}: in.db\n")
    assert find_dotfile(inner) == nearest


def test_old_backlinks_dotfile_is_an_error(tmp_path: Path) -> None:
    (tmp_path / ".backlinks").write_text(f"{DB_KEY}: x.db\n", "utf-8")
    with pytest.raises(SettingsError, match="rename it to .markdown_linker"):
        find_dotfile(tmp_path / "a")


def test_load_dotfile_resolves_relative_paths(tmp_path: Path) -> None:
    path = write_dotfile(
        tmp_path, f"{DB_KEY}: .git/b.db\nROOT_DIR: wiki\nSOM_VAR: 3\n"
    )
    assert load_dotfile(path) == {
        DB_KEY: str(tmp_path / ".git" / "b.db"),
        "ROOT_DIR": str(tmp_path / "wiki"),
        "SOM_VAR": 3,
    }


def test_load_dotfile_keeps_absolute_and_expands_home(tmp_path: Path) -> None:
    root = tmp_path.parent / "wiki"
    path = write_dotfile(
        tmp_path, f"{DB_KEY}: ~/b.db\nROOT_DIR: {root.as_posix()}\n"
    )
    loaded = load_dotfile(path)
    assert loaded[DB_KEY] == str(Path.home() / "b.db")
    assert loaded["ROOT_DIR"] == str(root)


@pytest.mark.parametrize(
    "text, message",
    [
        ("- a\n- b\n", "mapping"),
        ("ROOT_DIR: wiki\n", DB_KEY),
        (f"{DB_KEY}: [unclosed\n", "YAML"),
        (f"{DB_KEY}: ''\n", DB_KEY),
    ],
)
def test_load_dotfile_rejects_bad_files(
    tmp_path: Path, text: str, message: str
) -> None:
    with pytest.raises(SettingsError, match=message):
        load_dotfile(write_dotfile(tmp_path, text))


def test_parse_assignments_types_values() -> None:
    assert parse_assignments(
        ["S=text", "N=3", "B=true", "L=[.md, .html]", "E=a=b", "Z="]
    ) == {
        "S": "text",
        "N": 3,
        "B": True,
        "L": [".md", ".html"],
        "E": "a=b",
        "Z": "",
    }


def test_parse_assignments_keeps_invalid_yaml_as_text() -> None:
    assert parse_assignments(["X=[oops"]) == {"X": "[oops"}


@pytest.mark.parametrize("item", ["novalue", "=x", " =x"])
def test_parse_assignments_rejects_bad_items(item: str) -> None:
    with pytest.raises(SettingsError, match="KEY=VALUE"):
        parse_assignments([item])


def test_resolve_precedence() -> None:
    merged = resolve(
        cli={"ROOT_DIR": "cli", "TAG_CASE": None},
        dotfile={
            "ROOT_DIR": "dot",
            "TAG_CASE": "upper",
            "DEFAULT_TYPE": "note",
        },
        db_config={
            "ROOT_DIR": "db",
            "TAG_CASE": "lower",
            "DEFAULT_TYPE": "idea",
            "CHANGE_ONLY": True,
        },
    )
    keys = ("ROOT_DIR", "TAG_CASE", "DEFAULT_TYPE", "CHANGE_ONLY")
    assert {k: merged[k] for k in keys} == {
        "ROOT_DIR": "cli",
        "TAG_CASE": "upper",
        "DEFAULT_TYPE": "note",
        "CHANGE_ONLY": True,
    }


def test_resolve_falls_back_to_defaults() -> None:
    assert resolve({}, {}, {}) == DEFAULTS


def test_resolve_wraps_single_file_type() -> None:
    assert resolve({}, {"BACKLINK_FILE_TYPES": ".HTML"}, {})[
        "BACKLINK_FILE_TYPES"
    ] == [".html"]


def test_resolve_rejects_non_bool_change_only() -> None:
    with pytest.raises(SettingsError, match="CHANGE_ONLY"):
        resolve({}, {"CHANGE_ONLY": "yes please"}, {})


def test_resolve_normalizes_tag_case() -> None:
    assert resolve({}, {"TAG_CASE": " Upper "}, {})["TAG_CASE"] == "upper"


def test_resolve_rejects_unknown_tag_case() -> None:
    with pytest.raises(SettingsError, match="TAG_CASE"):
        resolve({}, {}, {"TAG_CASE": "shouty"})


def test_resolve_page_types_default_and_normalized() -> None:
    assert "quote" in resolve({}, {}, {})["PAGE_TYPES"]
    assert resolve({}, {"PAGE_TYPES": " Essay "}, {})["PAGE_TYPES"] == ["essay"]
    assert resolve({}, {}, {"PAGE_TYPES": ["A", "b "]})["PAGE_TYPES"] == [
        "a",
        "b",
    ]


def test_old_db_key_in_dotfile_names_the_rename(tmp_path: Path) -> None:
    path = write_dotfile(tmp_path, "SQLLIGHT_DB_PATH: x.db\n")
    with pytest.raises(SettingsError, match="renamed: use SQLITE_DB_PATH"):
        load_dotfile(path)


def test_old_db_key_in_config_names_the_rename() -> None:
    with pytest.raises(SettingsError, match="renamed: use SQLITE_DB_PATH"):
        check_not_reserved(["SQLLIGHT_DB_PATH"])


def test_mind_map_page_unset_by_default() -> None:
    assert resolve({}, {}, {})["MINDMAP_PAGE_LOC"] is None


@pytest.mark.parametrize(
    "value, expected",
    [
        ("maps/mind.md", "/maps/mind.md"),
        (" /Mind-Map.md ", "/Mind-Map.md"),
        ("../../up.md", "/up.md"),  # cannot escape ROOT_DIR
        ("", None),  # --config MINDMAP_PAGE_LOC= disables it
    ],
)
def test_mind_map_page_is_a_wiki_path(value: str, expected) -> None:
    assert resolve({}, {}, {"MINDMAP_PAGE_LOC": value})["MINDMAP_PAGE_LOC"] == (
        expected
    )


@pytest.mark.parametrize("value", ["maps/mind.txt", 3, ["a.md"], "/"])
def test_mind_map_page_rejects_non_markdown(value) -> None:
    with pytest.raises(SettingsError, match="MINDMAP_PAGE_LOC"):
        resolve({}, {}, {"MINDMAP_PAGE_LOC": value})


def test_type_check_settings_default_off() -> None:
    merged = resolve({}, {}, {})
    assert merged["DEFAULT_TYPE"] is None
    assert merged["TYPE_CHECK"] is False


def test_default_type_is_normalised() -> None:
    assert (
        resolve({}, {"DEFAULT_TYPE": " Quote "}, {})["DEFAULT_TYPE"] == "quote"
    )


def test_default_type_must_be_a_page_type() -> None:
    with pytest.raises(SettingsError, match="DEFAULT_TYPE must be one of"):
        resolve({}, {"DEFAULT_TYPE": "essay"}, {})
    custom = resolve({}, {"DEFAULT_TYPE": "essay", "PAGE_TYPES": ["essay"]}, {})
    assert custom["DEFAULT_TYPE"] == "essay"


@pytest.mark.parametrize("place", ["dotfile", "db"])
def test_ignore_type_check_was_replaced(place: str) -> None:
    given = {"IGNORE_TYPE_CHECK": True}
    with pytest.raises(SettingsError, match="replaced by TYPE_CHECK"):
        resolve({}, given if place == "dotfile" else {}, given)


def test_templates_dir_must_be_a_path() -> None:
    assert resolve({}, {}, {})["TEMPLATES_DIR"] is None
    with pytest.raises(SettingsError, match="TEMPLATES_DIR"):
        resolve({}, {"TEMPLATES_DIR": ["a"]}, {})
