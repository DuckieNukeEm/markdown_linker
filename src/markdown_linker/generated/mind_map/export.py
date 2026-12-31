"""``markdown_linker mindmap --export``: the mind map graph as a file, no
Wiki.js needed (the command line is in ``mind_map/cli.py``).

The graph is ``mind_map.build_graph`` over the database (read from a copy in
memory, so the file is never changed). Formats: ``json`` (the graph as is),
``dot`` (Graphviz), ``graphml`` (Gephi, yEd, Cytoscape) and ``html`` (the
Wiki.js viewer plus the data, in one page; it loads vis-network from a CDN).
"""

from __future__ import annotations

import html
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Mapping

from markdown_linker.config.settings import SettingsError
from markdown_linker.generated.mind_map import build_graph, wikijs_snippet
from markdown_linker.sql import PageDB, SQLite

Graph = Mapping[str, Any]
GRAPHML_NS = "http://graphml.graphdrawing.org/xmlns"


def _json(graph: Graph) -> str:
    return json.dumps(graph, indent=1, ensure_ascii=False) + "\n"


def _q(text: Any) -> str:
    """A DOT quoted string."""
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _dot(graph: Graph) -> str:
    lines = ["digraph mind_map {"]
    for n in graph["nodes"]:
        if n["kind"] == "tag":
            attrs = f"label={_q(n['title'])}, shape=box"
        else:
            attrs = f"label={_q(n['title'] or n['path'])}"
            attrs += f", type={_q(n['type'])}" if n.get("type") else ""
        lines.append(f"  {_q(n['id'])} [{attrs}];")
    for e in graph["edges"]:
        style = " [style=dashed]" if e["kind"] == "tag" else ""
        lines.append(f"  {_q(e['from'])} -> {_q(e['to'])}{style};")
    return "\n".join(lines) + "\n}\n"


def _graphml(graph: Graph) -> str:
    ET.register_namespace("", GRAPHML_NS)
    root = ET.Element(f"{{{GRAPHML_NS}}}graphml")
    for key, where in (
        ("label", "node"),
        ("kind", "all"),
        ("type", "node"),
        ("path", "node"),
    ):
        ET.SubElement(
            root,
            f"{{{GRAPHML_NS}}}key",
            {"id": key, "for": where, "attr.name": key, "attr.type": "string"},
        )
    g = ET.SubElement(
        root, f"{{{GRAPHML_NS}}}graph", id="mind_map", edgedefault="directed"
    )
    for n in graph["nodes"]:
        node = ET.SubElement(g, f"{{{GRAPHML_NS}}}node", id=n["id"])
        data = {"label": n["title"] or n.get("path"), **n}
        for key in ("label", "kind", "type", "path"):
            if data.get(key):
                item = ET.SubElement(node, f"{{{GRAPHML_NS}}}data", key=key)
                item.text = str(data[key])
    for e in graph["edges"]:
        edge = ET.SubElement(
            g, f"{{{GRAPHML_NS}}}edge", source=e["from"], target=e["to"]
        )
        ET.SubElement(edge, f"{{{GRAPHML_NS}}}data", key="kind").text = e[
            "kind"
        ]
    ET.indent(root)
    return ET.tostring(root, encoding="unicode", xml_declaration=True) + "\n"


def _html(graph: Graph) -> str:
    """The viewer finds the data in ``pre code.language-json``, as it does
    on the Wiki.js page; escaping keeps the data from ending the page."""
    return (
        '<!DOCTYPE html>\n<html>\n<head>\n<meta charset="utf-8">\n'
        "<title>Mind map</title>\n"
        f"{wikijs_snippet()}</head>\n<body>\n"
        f'<pre><code class="language-json">{html.escape(_json(graph))}'
        "</code></pre>\n</body>\n</html>\n"
    )


FORMATS = {"json": _json, "dot": _dot, "graphml": _graphml, "html": _html}


def render(graph: Graph, fmt: str) -> str:
    return FORMATS[fmt](graph)


def require_database(db_path: str) -> None:
    """SettingsError if the database doesn't exist (none is created)."""
    if not Path(db_path).is_file():
        raise SettingsError(
            f"database {db_path} not found: run markdown_linker first"
        )


def read_graph(db_path: str) -> Graph:
    """The mind map graph; SettingsError if the database doesn't exist."""
    require_database(db_path)
    with SQLite(db_path, in_memory=True) as database:
        page_db = PageDB(database)
        return build_graph(page_db.pull_md(), page_db.pull_mind_map())
