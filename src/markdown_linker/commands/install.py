"""Setup helpers behind ``markdown_linker init`` and ``hook install``: write
``.markdown_linker``, the git pre-commit hook, and the GitHub Action.

Nothing here overwrites a file it didn't write unless ``force`` is given.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from importlib import resources
from pathlib import Path
from typing import Optional

import yaml

from markdown_linker.config.settings import DB_KEY, DOTFILE, ROOT_KEY

HOOK_MARKER = "installed by markdown_linker hook install"
ACTION_PATH = Path(".github") / "workflows" / "markdown_linker.yml"
# Old module name kept: it is part of the log output.
log = logging.getLogger("markdown_linker.install")


class InstallError(RuntimeError):
    """A file is in the way, or there's no git repository."""


def git_top(start: Path) -> Optional[Path]:
    """The top of the git work tree containing ``start``; None outside git."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=start,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    return Path(out.strip()).resolve()


def _relative(path: Path, folder: Path) -> str:
    """``path`` relative to ``folder`` if it's inside, else absolute."""
    path = path.resolve()
    return (
        os.path.relpath(path, folder)
        if path.is_relative_to(folder)
        else str(path)
    )


def write_dotfile(
    folder: Path, root: Path, db: Optional[Path], force: bool
) -> dict[str, str]:
    """Write ``folder/.markdown_linker`` with SQLITE_DB_PATH and ROOT_DIR,
    both relative to ``folder`` when inside it. Default database: in .git
    when ``folder`` has one, so it's never committed."""
    path = folder / DOTFILE
    if path.exists() and not force:
        raise InstallError(
            f"{path} already exists: pass --force to replace it, or change "
            "it with markdown_linker config set"
        )
    if db is None:
        in_git = (folder / ".git").is_dir()
        db = folder / (
            ".git/markdown_linker.db" if in_git else "markdown_linker.db"
        )
    settings = {
        DB_KEY: _relative(db, folder),
        ROOT_KEY: _relative(root, folder),
    }
    path.write_text(yaml.safe_dump(settings, sort_keys=False), encoding="utf-8")
    log.info("wrote %s", path)
    return settings


def hook_script() -> str:
    """A pre-commit hook that runs the hook with this Python, so it works
    without the virtualenv being active."""
    return (
        f"#!/bin/sh\n# {HOOK_MARKER}\n"
        f'exec "{sys.executable}" -m markdown_linker.hook "$@"\n'
    )


def _hook_path(top: Path) -> Path:
    """Where git looks for pre-commit (follows core.hooksPath)."""
    out = subprocess.run(
        ["git", "rev-parse", "--git-path", "hooks/pre-commit"],
        cwd=top,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return top / out.strip()


def _write(path: Path, text: str, force: bool, ours: bool) -> None:
    """Write ``path``; refuse to replace a file we didn't write."""
    if path.exists() and not (force or ours):
        raise InstallError(f"{path} already exists: pass --force to replace it")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def install_hook(top: Path, force: bool) -> Path:
    path = _hook_path(top)
    ours = path.is_file() and HOOK_MARKER in path.read_text(errors="replace")
    _write(path, hook_script(), force, ours)
    path.chmod(path.stat().st_mode | 0o111)
    log.info("installed the pre-commit hook: %s", path)
    return path


def install_action(top: Path, force: bool) -> Path:
    path = top / ACTION_PATH
    template = (
        resources.files("markdown_linker") / "templates/github_action.yml"
    )
    _write(path, template.read_text(encoding="utf-8"), force, ours=False)
    log.info("wrote %s; commit and push it to turn it on", path)
    return path
