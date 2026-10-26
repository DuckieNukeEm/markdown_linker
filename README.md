# markdown_linker
This is a small python package that allows metadata to be collected from a collection of markdown documents, provides backlinking capabilities, and more

`backlinks` cross-links a wiki of markdown files (Wiki.js style). Every page
that another page links to gets a `# Backlinks` section listing those pages,
and link state is kept in a SQLite database so later runs only change what
changed.

## Install

Requires Python 3.9+. Installs the `backlinks` command.

```bash
pip install git+https://github.com/DuckieNukeEm/markdown_linker.git  # from GitHub
pip install .                                                        # from a clone
pip install -e ".[dev]"                                              # editable + test/lint tools
```

Or let the helper script create a `.venv` for you:

```bash
./install.sh          # .venv with the `backlinks` command
./install.sh --dev    # also pytest, black, isort, flake8
```

## Usage

```bash
.venv/bin/backlinks WIKI_ROOT /abs/path/wiki.db [FILES ...] [options]
```

| Option | Meaning |
|---|---|
| `FILES` | Pages to process. Default: every `.md` file under `WIKI_ROOT` (hidden folders such as `.git` are skipped). |
| `--validate-database` | Process every page and clean up pages that are in the database but gone from disk (deleted or moved). |
| `--change-only` | Only process pages modified since the last run finished (`LAST_UPDATE` in the `config` table; all pages if the database is empty). Ignored with `--validate-database`. Does not detect deleted pages. |
| `--deleted PATH ...` | Pages that were deleted or moved away (their old paths). |
| `--types EXT ...` | File types allowed to receive a backlinks section. Default `.md`. |
| `--dry-run` | Report which pages would change; write no files and no database rows. |
| `-q` | Only report problems. |

Exit code 2 means two pages share the same `id`; nothing was changed.

Try `--dry-run` first: on the first run every page missing `id`, `backlink`
or `lock` in its front matter gets them added.

## How links work

Links are wiki-root paths: `/` is `WIKI_ROOT`, so `[Ted](/not/ted.md)` points
at `WIKI_ROOT/not/ted.md`. Links inside code blocks or inline code are
ignored. Images, other file types, URLs and broken links are recorded in the
database but never receive a backlinks section.

A backlinks section looks like this and is kept sorted by title:

```markdown
# Backlinks

- [Alpha](/alpha.md)
- [Beta](/notes/beta.md)
```

## Front matter flags

| Key | Effect |
|---|---|
| `id` | Unique page id. Generated (32 hex chars) if missing. |
| `backlink: false` | The page gets no backlinks section; any existing one is removed. |
| `lock: true` | The page is read-only: the tool never writes to it. Its own links still create backlinks in other pages. A locked page missing `id`, `backlink` or `lock` is skipped with a warning. |

## Development

```bash
./install.sh --dev
.venv/bin/pytest --cov=src/backlinks --cov-report=term-missing
```
