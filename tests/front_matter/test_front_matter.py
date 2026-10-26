"""Tests for backlinks.front_matter."""

import pytest

from backlinks.front_matter import (
    YAML_FIELDS,
    FrontMatterError,
    dict_to_yaml,
    pull_yaml,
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


def test_dict_to_yaml_orders_known_fields_first_then_extras() -> None:
    text = dict_to_yaml({"zeta": 1, "title": "t", "alpha": 2, "id": "x"})
    assert text == "---\nid: x\ntitle: t\nzeta: 1\nalpha: 2\n---"


def test_dict_to_yaml_writes_none_as_empty_value() -> None:
    assert dict_to_yaml({"description": None}) == "---\ndescription:\n---"


def test_dict_to_yaml_does_not_wrap_long_values() -> None:
    long_text = "word " * 40 + "end"
    assert dict_to_yaml({"description": long_text}).count("\n") == 2


def test_dict_to_yaml_empty_dict() -> None:
    assert dict_to_yaml({}) == "---\n---"


def test_dict_to_yaml_requotes_strings_with_colons() -> None:
    # Documented PyYAML limitation: quoting style may change, value does not.
    data, _ = yaml_to_dict('title: "Hello: world"')
    assert "title: 'Hello: world'" in dict_to_yaml(data)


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
