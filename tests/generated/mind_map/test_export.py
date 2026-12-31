"""The export renderers (``markdown_linker mindmap --export``)."""

import json
import xml.etree.ElementTree as ET

from markdown_linker.generated.mind_map import MARKER
from markdown_linker.generated.mind_map.export import render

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
