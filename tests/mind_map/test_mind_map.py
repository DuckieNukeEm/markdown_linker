"""The generated mind map page: graph building, rendering and writing."""

import json
import re
from pathlib import Path

import pytest

from markdown_linker.mind_map import (
    MARKER,
    build_graph,
    parse_page,
    render_page,
    wikijs_snippet,
    write_mind_map,
)
from markdown_linker.sql import PageDB, SQLite

PAGES = [
    {
        "unique_id": "b",
        "file_path": "/sub/b.md",
        "title": "Beta",
        "type": None,
        "edit_date": None,
    },
    {
        "unique_id": "a",
        "file_path": "/a.md",
        "title": "Alpha",
        "type": "note",
        "edit_date": "2026-01-02T03:04:05.006Z",
    },
]
EDGES = [
    {"source_id": "a", "target": "b", "link_type": "linked"},
    {"source_id": "a", "target": "b", "link_type": "linked"},  # /b.md#x too
    {"source_id": "a", "target": None, "link_type": "linked"},  # untracked
    {"source_id": "b", "target": "a", "link_type": "tag"},  # tag named "a"
]


def test_build_graph_nodes_and_edges() -> None:
    graph = build_graph(PAGES, EDGES)
    assert graph[MARKER] == 1
    assert graph["nodes"] == [
        {
            "id": "a",
            "kind": "page",
            "path": "/a",
            "title": "Alpha",
            "type": "note",
            "updated": "2026-01-02T03:04:05.006Z",
        },
        {
            "id": "b",
            "kind": "page",
            "path": "/sub/b",
            "title": "Beta",
            "type": None,
            "updated": None,
        },
        {"id": "tag:a", "kind": "tag", "title": "a", "updated": None},
    ]
    assert graph["edges"] == [
        {"from": "a", "kind": "linked", "to": "b"},
        {"from": "b", "kind": "tag", "to": "tag:a"},
    ]


def test_render_page_has_wiki_js_front_matter_and_one_json_block() -> None:
    text = render_page(build_graph(PAGES, EDGES))
    assert text.startswith("---\ntitle: Mind Map\n")
    assert "published: true\n" in text
    assert len(re.findall(r"^```", text, re.M)) == 2
    assert parse_page(text) == build_graph(PAGES, EDGES)
    assert parse_page(text.replace("\n", "\r\n")) == build_graph(PAGES, EDGES)


def test_render_page_keeps_fence_safe_titles() -> None:
    pages = [
        {
            "unique_id": "x",
            "file_path": "/x.md",
            "title": "evil\n```\nbreak",
            "type": None,
        }
    ]
    text = render_page(build_graph(pages, []))
    assert len(re.findall(r"^```", text, re.M)) == 2
    assert parse_page(text)["nodes"][0]["title"] == "evil\n```\nbreak"


def test_render_page_is_one_line_per_item() -> None:
    text = render_page(build_graph(PAGES, EDGES))
    assert (
        sum('"kind": "page", "path"' in line for line in text.splitlines()) == 2
    )


def test_render_page_empty_graph_is_valid_json() -> None:
    assert parse_page(render_page(build_graph([], [])))["nodes"] == []


def test_parse_page_without_block_is_none() -> None:
    assert parse_page("---\ntitle: x\n---\nno json\n") is None


@pytest.fixture
def page_db(tmp_path: Path):
    database = SQLite(tmp_path / "wiki.db")
    page_db = PageDB(database)
    page_db.update_md("a", "/a.md", "Alpha", None, ["T"], "note")
    yield page_db
    database.close()


def test_write_mind_map_creates_folders_and_reports_change(
    tmp_path: Path, page_db: PageDB
) -> None:
    root = tmp_path / "wiki"
    root.mkdir()
    assert write_mind_map(page_db, str(root), "/maps/mind.md") is True
    graph = parse_page((root / "maps" / "mind.md").read_text(encoding="utf-8"))
    assert {n["id"] for n in graph["nodes"]} == {"a", "tag:T"}
    assert graph["edges"] == [{"from": "a", "kind": "tag", "to": "tag:T"}]


def test_write_mind_map_unchanged_is_not_rewritten(
    tmp_path: Path, page_db: PageDB
) -> None:
    write_mind_map(page_db, str(tmp_path), "/m.md")
    path = tmp_path / "m.md"
    before = path.stat().st_mtime_ns
    assert write_mind_map(page_db, str(tmp_path), "/m.md") is False
    assert path.stat().st_mtime_ns == before


def test_write_mind_map_dry_run_writes_nothing(
    tmp_path: Path, page_db: PageDB
) -> None:
    assert write_mind_map(page_db, str(tmp_path), "/m.md", dry_run=True)
    assert not (tmp_path / "m.md").exists()


def test_parsed_json_round_trips_unicode(
    tmp_path: Path, page_db: PageDB
) -> None:
    page_db.update_md("u", "/u.md", "Café ✓", None, [], None)
    write_mind_map(page_db, str(tmp_path), "/m.md")
    text = (tmp_path / "m.md").read_text(encoding="utf-8")
    assert "Café ✓" in text
    assert json.dumps(parse_page(text))  # still valid JSON


def test_wikijs_snippet_is_a_pinned_marker_driven_script() -> None:
    snippet = wikijs_snippet()
    assert snippet.lstrip().startswith("<!--")
    assert "<script>" in snippet and snippet.rstrip().endswith("</script>")
    assert MARKER in snippet
    assert "vis-network@9.1.9/" in snippet


@pytest.mark.parametrize("mode", ["pages", "tag-hubs", "tag-index"])
def test_wikijs_snippet_has_all_three_views(mode: str) -> None:
    assert f'"{mode}"' in wikijs_snippet()


@pytest.mark.parametrize("unsafe", ["innerHTML", "document.write", "onclick="])
def test_wikijs_snippet_never_parses_page_text_as_html(unsafe: str) -> None:
    assert unsafe not in wikijs_snippet()  # titles and tags are untrusted


@pytest.mark.parametrize("needle", ["Show tags", '"pages-notags"'])
def test_wikijs_snippet_has_tag_toggle(needle: str) -> None:
    assert needle in wikijs_snippet()


@pytest.mark.parametrize(
    "needle", ["aria-pressed", '"All types"', "hiddenTypes", "data-type"]
)
def test_wikijs_snippet_has_type_toggles(needle: str) -> None:
    assert needle in wikijs_snippet()


@pytest.mark.parametrize("needle", ["filterQuery", 'el("mark"', "Filter: "])
def test_wikijs_snippet_highlights_then_filters(needle: str) -> None:
    assert needle in wikijs_snippet()


def test_tag_updated_is_newest_of_its_pages() -> None:
    pages = [
        {
            "unique_id": u,
            "file_path": f"/{u}.md",
            "title": u,
            "type": None,
            "edit_date": d,
        }
        for u, d in [
            ("a", "2025-01-01T00:00:00.000Z"),
            ("b", "2026-03-01T00:00:00.000Z"),
            ("c", None),
        ]
    ]
    edges = [
        {"source_id": u, "target": tag, "link_type": "tag"}
        for u, tag in [("a", "x"), ("b", "x"), ("c", "x"), ("c", "y")]
    ]
    tags = {
        n["id"]: n["updated"]
        for n in build_graph(pages, edges)["nodes"]
        if n["kind"] == "tag"
    }
    assert tags == {"tag:x": "2026-03-01T00:00:00.000Z", "tag:y": None}


@pytest.mark.parametrize(
    "needle", ['type: "range"', 'type: "date"', '"Dim"', '"Hide"', "updated"]
)
def test_wikijs_snippet_has_date_filter(needle: str) -> None:
    assert needle in wikijs_snippet()
