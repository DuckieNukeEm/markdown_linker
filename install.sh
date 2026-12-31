#!/usr/bin/env bash
# Install markdown_linker into a virtual environment and expose `markdown_linker`.
#
#   ./install.sh           install into ./.venv
#   ./install.sh --dev     also install test/lint tools (pytest, black, ...)
#   VENV=~/venvs/wiki ./install.sh   use another venv location
set -euo pipefail

cd "$(dirname "$0")"
VENV="${VENV:-.venv}"
PYTHON="${PYTHON:-python3}"
EXTRAS=""
[[ "${1:-}" == "--dev" ]] && EXTRAS="[dev]"

if ! "$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    echo "error: Python 3.10+ required ($("$PYTHON" --version 2>&1))" >&2
    exit 1
fi

[[ -d "$VENV" ]] || "$PYTHON" -m venv "$VENV"
"$VENV/bin/python" -m pip install --quiet --upgrade pip
"$VENV/bin/python" -m pip install --quiet --editable ".$EXTRAS"

echo "installed: $VENV/bin/markdown_linker"
echo "run:       $VENV/bin/markdown_linker --help"
