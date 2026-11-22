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
.venv/bin/backlinks [FILES ...] [--root WIKI_ROOT] [--db /path/wiki.db] [options]
```

`--root` and `--db` can be left out when a `.backlinks` file or the database's
`config` table supplies them (see [How it works](#how-it-works)).

| Option | Meaning |
|---|---|
| `FILES` | Pages to process. Default: every `.md` file under the root (hidden folders such as `.git` are skipped). |
| `--root DIR` | Wiki root directory (`/` in links). |
| `--db PATH` | SQLite database. |
| `--validate-database` | Process every page and clean up pages that are in the database but gone from disk (deleted or moved). |
| `--change-only` | Only process pages modified since the last run finished (`LAST_UPDATE` in the `config` table; all pages if the database is empty). Ignored with `--validate-database`. Does not detect deleted pages. |
| `--deleted PATH ...` | Pages that were deleted or moved away (their old paths). |
| `--types EXT ...` | File types allowed to receive a backlinks section. Default `.md`. |
| `--tag-case MODE` | Recase tags: `keep` (default), `lower`, `upper` or `proper`. See TAG CASE below. |
| `--dry-run` | Report which pages would change; write no files and no database rows. |
| `--config KEY=VALUE ...` | Store settings in the `config` table, then exit. Values are parsed as YAML (`[.md, .html]`, `true`, `3`). |
| `--del-config KEY ...` | Delete settings from the `config` table, then exit. |
| `-q` | Only report problems. |

Try `--dry-run` first: on the first run every page missing `id`, `backlink`
or `lock` in its front matter gets them added.

Each run records its inputs under `LAST_RUN` in the `config` table.

## How it works

`backlinks --help` and `backlinks-hook --help` print the same text.

```text
HOW IT WORKS
  Each run reads pages, records their links in a SQLite DB, and writes a
  "# Backlinks" section into every page that is linked to.

WHERE SETTINGS COME FROM  (first match wins)
  1. command-line flags        --root, --db, --types, --tag-case ...
  2. .backlinks                YAML file, found by walking up from the cwd
  3. config table in the DB    set with --config / removed with --del-config
  4. built-in defaults

.backlinks  (YAML mapping; relative paths resolve against its folder)
  SQLLIGHT_DB_PATH: .git/backlinks.db    required
  ROOT_DIR: .                            optional (default: its folder)
  BACKLINK_FILE_TYPES: [.md, .html]      optional
  CHANGE_ONLY: false                     optional
  TAG_CASE: keep                         optional: keep, lower, upper, proper
  PAGE_TYPES: [note, quote, book, ...]   optional: allowed page types

TAG CASE
  Recases every tag, in the DB and in each page's front matter. A page is
  only rewritten when a run reads it (FILES, --change-only, the hook) or
  on --validate-database. Locked pages keep their tags; the DB is recased.

PAGE TYPE
  An optional "type:" in front matter (note, quote, ...) is stored in
  md_tracker.type, trimmed and lowercased. Values not in PAGE_TYPES are
  stored as NULL with a warning. Pages are never rewritten for it.
  Default PAGE_TYPES: note, quote, book, landing, recipe, idea, plan,
  connection, howto.

MIND MAP
  View mind_map: one row per edge, source -> target, with columns
  source_id, source_title, source_type, target, target_title, target_type,
  target_kind. target_kind is 'page' (target is a page id) or 'tag'
  (the tag is the node; target_title and target_type are NULL).

STORING SETTINGS IN THE DB
  backlinks --config KEY=VALUE [KEY=VALUE ...]   values parsed as YAML
  backlinks --del-config KEY [KEY ...]
  Neither runs a pass. SQLLIGHT_DB_PATH, LAST_UPDATE and LAST_RUN are reserved.

GIT PRE-COMMIT HOOK
  printf '#!/bin/sh\nexec backlinks-hook\n' > .git/hooks/pre-commit
  chmod +x .git/hooks/pre-commit
  On commit: processes staged pages (deletes and renames included), stages the
  pages it rewrote, and aborts if one of those has unstaged edits.
  Seed a new DB first: backlinks --validate-database
  Skip once: git commit --no-verify

EXIT CODES
  0 ok   1 settings error, or unstaged edits (hook)   2 duplicate page ids
```

A commit that only deletes pages makes the hook run a full pass, so the
pages that linked to them get cleaned up.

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
