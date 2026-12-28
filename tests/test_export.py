"""``markdown_linker export --format json|dot|graphml|html [-o FILE]``."""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from conftest import md_page

from markdown_linker.export import render
from markdown_linker.main import cli
from markdown_linker.mind_map import MARKER

GRAPH = {
    MARKER: 1,
    "nodes": [
        {
            "id": "a",
            "kind": "page",
            "path": "/a",
            "title": 'Al "pha"',
            "type": "note",
            "updated": None,
        },
        {
            "id": "b",
            "kind": "page",
            "path": "/b",
            "title": "B & <c>",
            "type": None,
            "updated": None,
        },
        {"id": "tag:x", "kind": "tag", "title": "x", "updated": None},
    ],
    "edges": [
        {"from": "a", "kind": "linked", "to": "b"},
        {"from": "a", "kind": "tag", "to": "tag:x"},
    ],
}


def test_json_is_the_graph() -> None:
    assert json.loads(render(GRAPH, "json")) == GRAPH


def test_dot() -> None:
    text = render(GRAPH, "dot")
    assert text.startswith("digraph mind_map {\n") and text.endswith("}\n")
    assert '"a" [label="Al \\"pha\\"", type="note"];' in text
    assert '"tag:x" [label="x", shape=box];' in text
    assert '"a" -> "b";' in text
    assert '"a" -> "tag:x" [style=dashed];' in text


def test_graphml_parses() -> None:
    ns = {"g": "http://graphml.graphdrawing.org/xmlns"}
    root = ET.fromstring(render(GRAPH, "graphml"))
    nodes = root.findall("g:graph/g:node", ns)
    assert [n.get("id") for n in nodes] == ["a", "b", "tag:x"]
    labels = [n.find("g:data[@key='label']", ns).text for n in nodes]
    assert labels == ['Al "pha"', "B & <c>", "x"]
    edges = root.findall("g:graph/g:edge", ns)
    assert [(e.get("source"), e.get("target")) for e in edges] == [
        ("a", "b"),
        ("a", "tag:x"),
    ]


def test_html_holds_viewer_and_escaped_data() -> None:
    text = render(GRAPH, "html")
    assert text.startswith("<!DOCTYPE html>")
    assert 'var MARKER = "markdown_linker_mind_map";' in text  # the viewer
    start = text.index('<pre><code class="language-json">')
    assert "B &amp; &lt;c&gt;" in text[start:]  # data can't break the page


@pytest.fixture
def wiki(site) -> Path:
    root = site()
    (root / "a.md").write_text(
        md_page("a", "Alpha", "[B](/b.md)\n", "tags: x\n")
    )
    (root / "b.md").write_text(md_page("b", "Beta"))
    assert cli(["-q"]) == 0
    return root


def test_cli_prints_json(wiki: Path, capsys: pytest.CaptureFixture) -> None:
    capsys.readouterr()
    assert cli(["export"]) == 0
    graph = json.loads(capsys.readouterr().out)
    assert {n["title"] for n in graph["nodes"]} == {"Alpha", "Beta", "x"}
    assert len(graph["edges"]) == 2


def test_cli_writes_file_and_leaves_db_alone(wiki: Path) -> None:
    db = wiki.parent / "wiki.db"
    before = db.read_bytes()
    assert cli(["export", "--format", "dot", "-o", "out/map.dot"]) == 0
    assert '"a" -> "b";' in (wiki.parent / "out" / "map.dot").read_text()
    assert db.read_bytes() == before


def test_cli_missing_database(site, caplog: pytest.LogCaptureFixture) -> None:
    root = site()
    assert cli(["export"]) == 1
    assert "run markdown_linker first" in caplog.text
    assert not (root.parent / "wiki.db").exists()


def test_cli_rejects_unknown_format(site) -> None:
    site()
    with pytest.raises(SystemExit):
        cli(["export", "--format", "png"])
