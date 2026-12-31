"""Sphinx configuration.

Build:  .venv/bin/python -m sphinx -W -b html docs docs/_build/html

The command-line reference is generated from the parsers on every build, so
it always matches the code.
"""

import contextlib
import io
import os
import sys
from pathlib import Path

DOCS = Path(__file__).parent
sys.path.insert(0, str(DOCS.parent / "src"))

from markdown_linker import hook, main  # noqa: E402  (needs src on sys.path)
from markdown_linker.commands import cli as main_cli  # noqa: E402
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
(GENERATED / "help.txt").write_text(main_cli._parser().format_help())
(GENERATED / "hook_help.txt").write_text(hook._parser().format_usage())
(GENERATED / "mdpage_help.txt").write_text(mdpage_cli._parser().format_help())


def _help(cli, argv: list[str]) -> str:
    """The ``-h`` text of a command or subcommand, options only."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            cli(argv + ["-h"])
        except SystemExit:
            pass
    return out.getvalue().split("\n\nHOW IT WORKS")[0]  # drop the long epilog


os.environ["COLUMNS"] = "80"  # argparse wraps to the terminal; keep it fixed
for name, cli, argv in [
    ("run", main.cli, []),
    ("init", main.cli, ["init"]),
    ("hook_cmd", main.cli, ["hook"]),
    ("hook_install", main.cli, ["hook", "install"]),
    ("config", main.cli, ["config"]),
    ("config_set", main.cli, ["config", "set"]),
    ("config_unset", main.cli, ["config", "unset"]),
    ("config_get", main.cli, ["config", "get"]),
    ("config_show", main.cli, ["config", "show"]),
    ("mindmap", main.cli, ["mindmap"]),
    ("report", main.cli, ["report"]),
    ("move", main.cli, ["move"]),
    ("delete", main.cli, ["delete"]),
    ("mentions", main.cli, ["mentions"]),
    ("hook", hook._parser().parse_args, []),
    ("mdpage", mdpage_cli._parser().parse_args, []),
    ("mdpage_new", mdpage_cli._parser().parse_args, ["new"]),
    ("mdpage_search", mdpage_cli._parser().parse_args, ["search"]),
    ("mdpage_link", mdpage_cli._parser().parse_args, ["link"]),
]:
    (GENERATED / f"cmd_{name}.txt").write_text(_help(cli, argv))
# One line, for ``.. include:: _generated/default_types.txt`` in a sentence.
(GENERATED / "default_types.txt").write_text(
    ", ".join(f"``{t}``" for t in DEFAULT_PAGE_TYPES) + "\n"
)
