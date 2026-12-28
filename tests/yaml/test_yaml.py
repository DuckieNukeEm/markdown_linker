"""Tests for markdown_linker.yaml."""

import pytest

from markdown_linker.yaml import (
    DEFAULT_PAGE_TYPES,
    TAG_CASES,
    YAML_FIELDS,
    FrontMatterError,
    apply_case,
    dict_to_yaml,
    is_false,
    normalize_type,
    pull_yaml,
    recase_tags,
    split_tags,
    yaml_splitter,
    yaml_to_dict,
)

WIKI_YAML = """\
id: 3f2a9c1e5b7d4e8f9a0b1c2d3e4f5a6b
title: Test Document
description: A document used for unit testing
published: true
date: 2024-01-01T12:34:56.789Z
tags: a, b, c, a and b, d
editor: markdown
dateCreated: 2023-12-31T08:00:00.000Z
backlink: true
lock: false"""

BODY = "# Heading\n\nSome text with a [link](/not/ted.md).\n"

WIKI_PAGE = f"---\n{WIKI_YAML}\n---\n{BODY}"


# ---------------------------------------------------------------------------
# YAML_FIELDS
# ---------------------------------------------------------------------------


def test_yaml_fields_match_wiki_js_spelling() -> None:
    assert YAML_FIELDS == (
        "id",
        "title",
        "description",
        "published",
        "date",
        "tags",
        "type",
        "editor",
        "dateCreated",
        "backlink",
        "lock",
    )


# ---------------------------------------------------------------------------
# yaml_splitter
# ---------------------------------------------------------------------------


def test_yaml_splitter_separates_front_matter_from_body() -> None:
    assert yaml_splitter(WIKI_PAGE) == (WIKI_YAML, BODY)


def test_yaml_splitter_without_front_matter_returns_empty_yaml() -> None:
    assert yaml_splitter(BODY) == ("", BODY)


def test_yaml_splitter_handles_empty_front_matter() -> None:
    assert yaml_splitter("---\n---\nbody") == ("", "body")


def test_yaml_splitter_handles_crlf_line_endings() -> None:
    assert yaml_splitter("---\r\nid: x\r\n---\r\nbody") == ("id: x", "body")


def test_yaml_splitter_ignores_dashes_later_in_the_document() -> None:
    text = "intro\n---\nnot: yaml\n---\n"
    assert yaml_splitter(text) == ("", text)


# ---------------------------------------------------------------------------
# yaml_to_dict
# ---------------------------------------------------------------------------


def test_yaml_to_dict_keeps_dates_and_tags_as_written() -> None:
    data, _ = yaml_to_dict(WIKI_YAML)
    assert data["date"] == "2024-01-01T12:34:56.789Z"
    assert data["dateCreated"] == "2023-12-31T08:00:00.000Z"
    assert data["tags"] == "a, b, c, a and b, d"
    assert data["published"] is True


def test_yaml_to_dict_unchanged_when_required_keys_present() -> None:
    data, changed = yaml_to_dict(WIKI_YAML)
    assert changed is False
    assert data["id"] == "3f2a9c1e5b7d4e8f9a0b1c2d3e4f5a6b"


def test_yaml_to_dict_appends_missing_keys_after_existing_ones() -> None:
    data, _ = yaml_to_dict("title: New page\ndate: 2024")
    assert list(data) == ["title", "date", "id", "backlink", "lock"]


def test_yaml_to_dict_adds_missing_required_keys() -> None:
    data, changed = yaml_to_dict("title: New page")
    assert changed is True
    assert data["title"] == "New page"
    assert data["lock"] is False
    assert data["backlink"] is True
    assert len(data["id"]) == 32
    int(data["id"], 16)  # hex


def test_yaml_to_dict_treats_empty_id_as_missing() -> None:
    data, changed = yaml_to_dict("id:\ntitle: x\nlock: false\nbacklink: true")
    assert changed is True
    assert data["id"]


def test_yaml_to_dict_generates_unique_ids() -> None:
    ids = {yaml_to_dict("title: x")[0]["id"] for _ in range(1000)}
    assert len(ids) == 1000


def test_yaml_to_dict_keeps_unknown_keys() -> None:
    data, _ = yaml_to_dict(WIKI_YAML + "\ncustom: value")
    assert data["custom"] == "value"


def test_yaml_to_dict_empty_input_gets_defaults() -> None:
    data, changed = yaml_to_dict("")
    assert changed is True
    assert set(data) == {"id", "lock", "backlink"}


def test_yaml_to_dict_raises_front_matter_error_on_bad_yaml() -> None:
    with pytest.raises(FrontMatterError):
        yaml_to_dict("tags: a: b, c")


def test_yaml_to_dict_raises_front_matter_error_on_non_mapping() -> None:
    with pytest.raises(FrontMatterError):
        yaml_to_dict("- just\n- a list")


# ---------------------------------------------------------------------------
# dict_to_yaml
# ---------------------------------------------------------------------------


def test_dict_to_yaml_round_trips_wiki_front_matter_exactly() -> None:
    data, _ = yaml_to_dict(WIKI_YAML)
    assert dict_to_yaml(data) == f"---\n{WIKI_YAML}\n---"


def test_dict_to_yaml_keeps_existing_key_order() -> None:
    text = dict_to_yaml({"zeta": 1, "title": "t", "alpha": 2, "id": "x"})
    assert text == "---\nzeta: 1\ntitle: t\nalpha: 2\nid: x\n---"


def test_wiki_js_front_matter_round_trips_exactly() -> None:
    # Wiki.js order (id after dateCreated) and "key: " for empty values.
    wiki_js = (
        "title: The Silver Rule\ndescription: \npublished: true\n"
        "date: 2026-01-19T16:43:16.523Z\ntags: actions, morality\n"
        "editor: markdown\ndateCreated: 2025-11-25T16:55:17.534Z\n"
        "id: 8582b05972564e37a3cc9efbbfe6dc13\nbacklink: true\nlock: false"
    )
    data, changed = yaml_to_dict(wiki_js)
    assert changed is False
    assert dict_to_yaml(data) == f"---\n{wiki_js}\n---"


def test_dict_to_yaml_writes_none_as_empty_value() -> None:
    assert dict_to_yaml({"description": None}) == "---\ndescription: \n---"


def test_dict_to_yaml_does_not_wrap_long_values() -> None:
    long_text = "word " * 40 + "end"
    assert dict_to_yaml({"description": long_text}).count("\n") == 2


def test_dict_to_yaml_empty_dict() -> None:
    assert dict_to_yaml({}) == "---\n---"


def test_dict_to_yaml_new_values_use_pyyaml_quoting() -> None:
    assert "title: 'Hello: world'" in dict_to_yaml({"title": "Hello: world"})


@pytest.mark.parametrize(
    "line",
    [
        'title: "Hello: world"',
        "description:",
        "description: ",
        "tags: Dynamic Systems, Data Science, ",
        "title: trailing space ",
        "published: true",
    ],
)
def test_unchanged_lines_are_kept_exactly_as_written(line: str) -> None:
    original = f"id: x\n{line}\nbacklink: true\nlock: false"
    data, _ = yaml_to_dict(original)
    assert dict_to_yaml(data, original) == f"---\n{original}\n---"


def test_changed_value_is_rewritten() -> None:
    original = 'id: x\ntitle: "Old"'
    data, _ = yaml_to_dict(original)
    assert dict_to_yaml({**data, "title": "New"}, original) == (
        "---\nid: x\ntitle: New\nbacklink: true\nlock: false\n---"
    )


def test_multiline_values_are_dumped_not_copied() -> None:
    original = "id: x\ntags:\n  - a\n  - b"
    data, _ = yaml_to_dict(original)
    assert dict_to_yaml(data, original).startswith(
        "---\nid: x\ntags:\n- a\n- b\n"
    )


def test_pull_yaml_keeps_inconsistent_spacing_per_file() -> None:
    text = (
        "---\nid: x\ndescription:\ntags: \nbacklink: true\nlock: false\n---\nB"
    )
    body, yaml_text, _, changed = pull_yaml(text)
    assert changed is False
    assert yaml_text + "\n" + body == text


def test_dict_to_yaml_does_not_mutate_input() -> None:
    data = {"zeta": 1, "id": "x"}
    dict_to_yaml(data)
    assert list(data) == ["zeta", "id"]


# ---------------------------------------------------------------------------
# pull_yaml
# ---------------------------------------------------------------------------


def test_pull_yaml_returns_body_yaml_text_dict_and_flag() -> None:
    body, yaml_text, data, changed = pull_yaml(WIKI_PAGE)
    assert body == BODY
    assert yaml_text == f"---\n{WIKI_YAML}\n---"
    assert data["title"] == "Test Document"
    assert changed is False


def test_pull_yaml_page_without_front_matter_gets_one() -> None:
    body, yaml_text, data, changed = pull_yaml(BODY)
    assert body == BODY
    assert changed is True
    assert yaml_text.startswith("---\nid: ")
    assert data["backlink"] is True


def test_flow_list_split_over_lines_is_dumped() -> None:
    original = "id: x\ntags: [a,\n  b]\nbacklink: true\nlock: false"
    data, _ = yaml_to_dict(original)
    assert data["tags"] == ["a", "b"]
    assert "tags:\n- a\n- b" in dict_to_yaml(data, original)


def test_yaml_splitter_allows_trailing_spaces_on_delimiters() -> None:
    assert yaml_splitter("---  \nid: x\n--- \nbody") == ("id: x", "body")


# ---------------------------------------------------------------------------
# tag case
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "case, expected",
    [
        ("keep", "machine learning, AI,ml-ops"),
        ("lower", "machine learning, ai,ml-ops"),
        ("upper", "MACHINE LEARNING, AI,ML-OPS"),
        ("proper", "Machine Learning, Ai,Ml-ops"),
    ],
)
def test_apply_case(case: str, expected: str) -> None:
    assert apply_case("machine learning, AI,ml-ops", case) == expected


def test_tag_cases_lists_every_mode() -> None:
    assert set(TAG_CASES) == {"keep", "lower", "upper", "proper"}


def test_apply_case_rejects_unknown_mode() -> None:
    with pytest.raises(ValueError, match="tag case"):
        apply_case("a", "shouty")


def test_recase_tags_keeps_shape() -> None:
    assert recase_tags("a, B", "upper") == "A, B"
    assert recase_tags(["ml ops", "AI", 3], "proper") == ["Ml Ops", "Ai", 3]
    assert recase_tags(None, "upper") is None


@pytest.mark.parametrize(
    "value, expected",
    [
        ("a, b,,a , ", ["a", "b"]),
        (["x", " y ", "", None, "x"], ["x", "y"]),
        (None, []),
        (2024, ["2024"]),
    ],
)
def test_split_tags(value, expected) -> None:
    assert split_tags(value) == expected


def tagged(tags: str, lock: str = "false") -> str:
    return (
        f"---\nid: x\ntitle:   Spaced\ntags: {tags}\n"
        f"backlink: true\nlock: {lock}\n---\nbody\n"
    )


def test_pull_yaml_recases_tags_and_keeps_other_lines() -> None:
    body, yaml_text, data, changed = pull_yaml(tagged("ml, AI"), "upper")
    assert changed is True
    assert data["tags"] == "ML, AI"
    assert yaml_text == (
        "---\nid: x\ntitle:   Spaced\ntags: ML, AI\n"
        "backlink: true\nlock: false\n---"
    )
    assert body == "body\n"


def test_pull_yaml_tags_already_in_case_are_unchanged() -> None:
    assert pull_yaml(tagged("ML, AI"), "upper")[3] is False


def test_pull_yaml_default_keeps_tags() -> None:
    _, _, data, changed = pull_yaml(tagged("ml, AI"))
    assert (data["tags"], changed) == ("ml, AI", False)


def test_pull_yaml_leaves_locked_page_tags_alone() -> None:
    _, _, data, changed = pull_yaml(tagged("ml, AI", lock="true"), "upper")
    assert (data["tags"], changed) == ("ml, AI", False)


# ---------------------------------------------------------------------------
# page type
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value, expected",
    [
        (" Quote ", "quote"),
        ("note", "note"),
        ("", None),
        ("  ", None),
        (None, None),
    ],
)
def test_normalize_type(value, expected) -> None:
    assert normalize_type(value) == expected


def test_default_page_types() -> None:
    assert DEFAULT_PAGE_TYPES == (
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
    )


@pytest.mark.parametrize(
    "value, expected",
    [
        (False, True),
        ("false", True),
        (" FALSE ", True),
        (True, False),
        ("no", False),
        (None, False),
    ],
)
def test_is_false(value, expected) -> None:
    assert is_false(value) is expected


def test_parse_front_matter_keeps_dates_and_adds_nothing() -> None:
    from markdown_linker.yaml import parse_front_matter

    parsed = parse_front_matter("title: x\ndate: 2026-10-11T17:12:13.033Z\n")
    assert parsed == {"title": "x", "date": "2026-10-11T17:12:13.033Z"}
    assert parse_front_matter("") == {}
