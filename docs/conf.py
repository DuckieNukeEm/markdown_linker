"""Sphinx configuration.

Build:  .venv/bin/python -m sphinx -W -b html docs docs/_build/html

The command-line reference is generated from the parsers on every build, so
it always matches the code.
"""

import sys
from pathlib import Path

DOCS = Path(__file__).parent
sys.path.insert(0, str(DOCS.parent / "src"))

from markdown_linker import hook, main  # noqa: E402  (needs src on sys.path)
from markdown_linker.yaml import DEFAULT_PAGE_TYPES  # noqa: E402
from mdpage import cli as mdpage_cli  # noqa: E402

project = "markdown_linker"
author = "Duckie NukeEm"
copyright = "2026, Duckie NukeEm"

extensions = ["sphinx.ext.autodoc", "sphinx.ext.viewcode"]
autodoc_member_order = "bysource"
autodoc_default_options = {"members": True, "undoc-members": False}
exclude_patterns = ["_build"]
html_theme = "alabaster"
html_theme_options = {
    "description": "Cross-links and backlinks for a markdown wiki"
}

GENERATED = DOCS / "_generated"
GENERATED.mkdir(exist_ok=True)
(GENERATED / "help.txt").write_text(main._parser().format_help())
(GENERATED / "hook_help.txt").write_text(hook._parser().format_usage())
(GENERATED / "mdpage_help.txt").write_text(mdpage_cli._parser().format_help())
# One line, for ``.. include:: _generated/default_types.txt`` in a sentence.
(GENERATED / "default_types.txt").write_text(
    ", ".join(f"``{t}``" for t in DEFAULT_PAGE_TYPES) + "\n"
)
