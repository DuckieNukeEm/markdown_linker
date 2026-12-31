"""Entry point (``markdown_linker = markdown_linker.main:cli``).

Kept so ``from markdown_linker.main import run`` and the console script keep
working. The code is in ``pipeline/run.py`` (one run) and ``commands/cli.py``
(the command line).
"""

from markdown_linker.commands.cli import cli
from markdown_linker.pipeline.run import (
    RunOptions,
    options_from,
    run,
    select_files,
)

__all__ = ["RunOptions", "cli", "options_from", "run", "select_files"]
