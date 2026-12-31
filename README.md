# markdown_linker
This is a small python package that allows metadata to be collected from a collection of markdown documents, provides backlinking capabilities, and more

`markdown_linker` cross-links a wiki of markdown files (Wiki.js style). Every page
that another page links to gets a `# Backlinks` section listing those pages,
and link state is kept in a SQLite database so later runs only change what
changed.

Full documentation: `docs/` (Sphinx). Build it with
`.venv/bin/python -m pip install -e ".[docs]" && .venv/bin/python -m sphinx -b html docs docs/_build/html`,
then open `docs/_build/html/index.html`.

A second command, `mdpage`, starts new pages from a template and opens them in
`$EDITOR` (`mdpage new`; `-N` to not open),
finds pages (`mdpage search [FOLDER] TERM...`, the whole wiki by default) and
prints links to them (`mdpage link`). `--type` defaults to `DEFAULT_TYPE`, and
`TEMPLATES_DIR` in `.markdown_linker` holds your own templates (`<type>.md`,
`default.md`) with `{header}`, `{title}`, `{tags}`, `{type}`, `{date}` and
`{citation}` filled in. See `docs/mdpage.rst`.

Maintenance: `markdown_linker report` lists broken links, unlinked pages, case-twin
tags and untyped pages; `markdown_linker move OLD NEW` moves a page and rewrites
links to it; `markdown_linker delete PAGE [--unlink]` deletes one and lists (or
unlinks) the links to it; `markdown_linker mentions [--fix]` finds titles written
but not linked. See `docs/maintenance.rst`.

## Install

Requires Python 3.10+. Installs the `markdown_linker` command.

```bash
pip install git+https://github.com/DuckieNukeEm/markdown_linker.git  # from GitHub
pip install .                                                        # from a clone
pip install -e ".[dev]"                                              # editable + test/lint tools
```

Or let the helper script create a `.venv` for you:

```bash
./install.sh          # .venv with the `markdown_linker` command
./install.sh --dev    # also pytest, black, isort, flake8
```

## Set up a wiki

In the wiki's folder, inside its git repository:

```bash
markdown_linker init
```

That writes `.markdown_linker` at the top of the repository
(`SQLITE_DB_PATH: .git/markdown_linker.db`, `ROOT_DIR`: this folder), installs
the git pre-commit hook, and runs once over every page. From then on every commit
updates backlinks for the pages it touches. `--no-run` skips the first run (to
preview it with `--dry-run`), `--no-hook` skips the hook, `--force` replaces an
existing `.markdown_linker` or hook.

- Hook only: `markdown_linker hook install`.
- With the [pre-commit](https://pre-commit.com) framework: use the
  `markdown-linker` hook from this repository (`.pre-commit-hooks.yaml`).
- Pages edited in the Wiki.js editor never pass through your hook:
  `markdown_linker hook install --github-action` writes a workflow that
  rebuilds backlinks on every push and commits the result back.

## Usage

```bash
.venv/bin/markdown_linker [run] [FILES ...] [--root WIKI_ROOT] [--db /path/wiki.db] [options]
```

`--root` and `--db` can be left out when a `.markdown_linker` file or the database's
`config` table supplies them (see [How it works](#how-it-works)).

| Option | Meaning |
|---|---|
| `FILES` | Pages to process, as file paths (`wiki/notes/a.md`) or wiki paths (`/notes/a.md`). Default: every `.md` file under the root (hidden folders such as `.git` are skipped). |
| `--root DIR` | Wiki root directory (`/` in links). |
| `--db PATH` | SQLite database. |
| `--validate-database` | Process every page and clean up pages that are in the database but gone from disk (deleted or moved). |
| `--change-only` | Only process pages modified since the last run finished (`LAST_UPDATE` in the `config` table; all pages if the database is empty). Ignored with `--validate-database`. Does not detect deleted pages. |
| `--deleted PATH ...` | Pages that were deleted or moved away (their old paths, as file or wiki paths). |
| `--types EXT ...` | File types allowed to receive a backlinks section. Default `.md`. |
| `--tag-case MODE` | Recase tags: `keep` (default), `lower`, `upper` or `proper`. See TAG CASE below. |
| `--default-type TYPE` | Give every page this run reads that has no `type:` this type (one of `PAGE_TYPES`). Also the `DEFAULT_TYPE` setting. |
| `--type-check` / `--no-type-check` | Ask for a type on untyped pages (with no terminal: stop, exit 3), or don't. Also the `TYPE_CHECK` setting, default `false`. |
| `--dry-run` | Write nothing; print what would change. For each page: backlinks added (`+`), removed (`-`) or retitled (`~`), and front-matter changes. For each table (`md_tracker`, `linkage`, `page_tag`): the rows that would be inserted, updated (only the changed columns) or deleted. Timestamps and `config` are left out. |
| `-q` | Only report problems. |

**Page types.** `type:` comes from `PAGE_TYPES` (plus `EXTRA_PAGE_TYPES`). With `DEFAULT_TYPE` set, every untyped page a run reads gets it. Otherwise untyped pages are left alone, unless `TYPE_CHECK` is on: then, in a terminal, you're asked for each untyped page (Enter skips it, `q` quits without changing anything), and with no terminal (the git hook, cron, piped input) the run stops before changing anything, prints which pages have no type and how to fix it, and exits 3. That blocks the commit when it happens in the hook.

**Other commands.**

| Command | What it does |
|---|---|
| `markdown_linker init` | Write `.markdown_linker`, install the hook, run once. |
| `markdown_linker hook install [--github-action]` | Install the pre-commit hook, or the GitHub Action. |
| `markdown_linker config set KEY=VALUE ... [--in-db]` | Write settings to `.markdown_linker` (created if missing; needs `SQLITE_DB_PATH`), or the database's `config` table with `--in-db`. Values are parsed as YAML (`[.md, .html]`, `true`, `3`). |
| `markdown_linker config unset KEY ... [--in-db]` | Remove settings. |
| `markdown_linker config get KEY` | Print the value a run would use. |
| `markdown_linker config show` | Print every setting and where it came from. |
| `markdown_linker mindmap [--page-loc PATH] [--dry-run]` | Write the mind map page now, from the database (default: the `MINDMAP_PAGE_LOC` setting). |
| `markdown_linker mindmap --snippet` | Print the mind map viewer to paste into Wiki.js Head HTML. Needs no database. |
| `markdown_linker mindmap -e [html\|json\|dot\|graphml] [-o FILE]` | Write the mind map graph to a file: a standalone viewer (default), data, Graphviz or GraphML. |
| `markdown_linker report [--json] [--fail-on CHECK ...] [--refresh]` | Broken links, unlinked pages, case-twin tags, untyped pages. `--json` for scripts; `--fail-on broken,orphans,case-tags,untyped` exits 4 when a chosen check finds something (for CI); `--refresh` runs first. |
| `markdown_linker move OLD NEW` | Move a page and rewrite every link to it. |
| `markdown_linker delete PAGE [--unlink]` | Delete a page; list the links to it, or turn them into text. |
| `markdown_linker mentions [--fix] [--min-length N]` | List (or link) other pages' titles written but not linked. |

Removed flags exit 2 and name their replacement: `--config` (now `config set --in-db`), `--del-config` (`config unset --in-db`), `--wikijs-snippet` (`mindmap --snippet`), `--MINDMAP_PAGE_LOC` and `--mindmap-page-loc` (`mindmap --page-loc`, or the `MINDMAP_PAGE_LOC` setting), the `snippet` and `export` commands (`mindmap --snippet`, `mindmap --export`), `--ignore-type-check` (`--no-type-check`, now the default). The `IGNORE_TYPE_CHECK` key is an error too: use `TYPE_CHECK`.

Try `--dry-run` first: on the first run every page missing `id`, `backlink`
or `lock` in its front matter gets them added.

Each run records its inputs under `LAST_RUN` in the `config` table.

## How it works

`markdown_linker --help` and `markdown_linker-hook --help` print the same text.

```text
HOW IT WORKS
  Each run reads pages, records their links in a SQLite DB, and writes a
  "# Backlinks" section into every page that is linked to.

COMMANDS
  markdown_linker init [--root DIR] [--db PATH] [--no-hook] [--no-run]
                       [--force]         write .markdown_linker, install the
                                         hook, run once over every page
  markdown_linker hook install [--github-action] [--force]
                                         the pre-commit hook (or a GitHub
                                         Action for Wiki.js editor changes)
  markdown_linker [run] [FILES] [flags]  one pass (flags above)
  markdown_linker config get KEY         the value a run would use
  markdown_linker config set KEY=VALUE ... [--in-db]
                                         write .markdown_linker (or the DB)
  markdown_linker config unset KEY ... [--in-db]
  markdown_linker config show            every setting and where it's from
  markdown_linker mindmap [--page-loc PATH] [--dry-run]
                                         write the mind map page now
  markdown_linker mindmap --snippet      mind map viewer for Wiki.js Head HTML
  markdown_linker mindmap -e [FORMAT] [-o FILE]
                                         the graph as html (default), json,
                                         dot or graphml
  markdown_linker report [--json] [--fail-on CHECK ...] [--refresh]
                                         broken links, unlinked pages,
                                         case-twin tags, untyped pages
  markdown_linker move OLD NEW [--dry-run]
                                         move a page, rewrite links to it
  markdown_linker delete PAGE [--unlink] [--dry-run]
                                         delete a page; list (or unlink)
                                         the links to it
  markdown_linker mentions [--fix] [--min-length N]
                                         titles written but not linked
  FILES, --deleted, OLD, NEW and PAGE take file paths or wiki paths
  (/notes/a.md).

WHERE SETTINGS COME FROM  (first match wins)
  1. command-line flags        --root, --db, --types, --tag-case ...
  2. .markdown_linker          YAML file, found by walking up from the cwd
  3. config table in the DB    config set --in-db / config unset --in-db
  4. built-in defaults
  An unknown key in 2 or 3 is an error.

.markdown_linker  (YAML mapping; relative paths resolve against its folder)
  SQLITE_DB_PATH: .git/markdown_linker.db
                                         required
  ROOT_DIR: .                            optional (default: its folder)
  BACKLINK_FILE_TYPES: [.md, .html]      optional
  CHANGE_ONLY: false                     optional
  TAG_CASE: keep                         optional: keep, lower, upper, proper
  PAGE_TYPES: [note, quote, book, ...]   optional: allowed page types
  EXTRA_PAGE_TYPES: [essay]              optional: added to PAGE_TYPES
  MINDMAP_PAGE_LOC: maps/mind-map.md     optional: no mind map page if unset
  DEFAULT_TYPE: note                     optional: type for untyped pages
  TYPE_CHECK: false                      optional: true asks for a type
  TEMPLATES_DIR: templates               optional: mdpage new's own templates
  PROPAGATE_TITLES: false                optional: a new title renames link
                                         text that was the old title
  BACKLINK_CONTEXT: false                optional: each backlink shows the
                                         line its link is on
  BACKLINK_GROUP_BY_TYPE: false          optional: backlinks under ## type
  TAG_PAGES_DIR: tags                    optional: a generated page per tag

TAG CASE
  Recases every tag, in the DB and in each page's front matter. A page is
  only rewritten when a run reads it (FILES, --change-only, the hook) or
  on --validate-database. Locked pages keep their tags; the DB is recased.

PAGE TYPE
  "type:" in front matter (note, quote, ...) is stored in md_tracker.type,
  trimmed and lowercased. Values not in PAGE_TYPES are stored as NULL with
  a warning. Default PAGE_TYPES:
    note, quote, book, landing, recipe, idea, plan, connection, howto,
    chapter
  A page this run reads with no type (locked pages are skipped):
    --default-type TYPE / DEFAULT_TYPE    gets TYPE
    else, --type-check / TYPE_CHECK: true
      in a terminal                       you are asked, page by page
                                          (Enter skips, q quits)
      no terminal (hook, cron, piped)     the run stops before writing,
                                          prints which pages, and exits 3
    else (the default)                    stays untyped
  --dry-run never asks; with the check on it lists the untyped pages.

MIND MAP
  View mind_map: one row per edge, source -> target. Columns: source_id,
  source_title, source_type, source_path, source_tags, target, target_title,
  target_type, target_path, target_tags, link_type. link_type is 'linked'
  (target is a tracked page id) or 'tag' (the tag is the node; the other
  target_* columns are NULL).
  With MINDMAP_PAGE_LOC set (a .md path relative to ROOT_DIR), every run
  rewrites that page, only if it changed, as a Wiki.js page holding the
  graph in one ```json block. The page is generated, so markdown_linker never
  reads it as a wiki page. Unset or deleted: the page stops being updated,
  but the file is not removed. To draw it, paste the output of
  markdown_linker mindmap --snippet into Wiki.js Head HTML (see the
  README).

GIT PRE-COMMIT HOOK
  markdown_linker hook install     (or: markdown_linker init)
  On commit: processes staged pages (deletes and renames included), stages the
  pages it rewrote, and aborts if one of those has unstaged edits.
  Seed a new DB first: markdown_linker --validate-database
  Skip once: git commit --no-verify

EXIT CODES
  0 ok   1 settings error, or unstaged edits (hook)
  2 duplicate page ids, or a bad or removed flag
  3 pages have no type and no terminal to ask (or you quit the prompt)
  4 report --fail-on: a chosen check found something
```

A commit that only deletes pages makes the hook run a full pass, so the
pages that linked to them get cleaned up.

## How links work

Every common link form is understood and resolved to a wiki path (`/` is
the wiki root):

- `[Ted](/not/ted.md)`, and relative `[Ted](ted.md)` / `[Ted](../not/ted.md)`
- Wiki.js style with no `.md` or with a locale: `[Ted](/not/ted)`, `[Ted](/en/not/ted)`
- wikilinks: `[[ted]]`, `[[Ted|text]]`, `[[ted#part]]` (file name, then page title)
- reference links: `[Ted][t]`, `[t][]`, `[t]` with `[t]: /not/ted.md`

Links inside code blocks or inline code are ignored. Images, other file
types, URLs and broken links are recorded in the database but never receive
a backlinks section. Full table: `docs/concepts.rst`.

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

## Mind map in Wiki.js

Everything mind map is under `markdown_linker mindmap`. Without Wiki.js,
`markdown_linker mindmap -e -o mind_map.html` writes the same viewer and data to one
file (also `-e json`, `dot`, `graphml`; see `docs/mind_map.rst`).

1. Choose where the page goes, relative to the wiki root:
   `markdown_linker config set MINDMAP_PAGE_LOC=maps/mind-map.md`, or put
   `MINDMAP_PAGE_LOC: maps/mind-map.md` in `.markdown_linker`. From then on every run (and
   the hook, which stages it) rewrites that page whenever the graph changes. To stop,
   use `markdown_linker config unset MINDMAP_PAGE_LOC`. The file is left in place; delete
   it yourself.
2. The page has Wiki.js front matter (`title: Mind Map`) and one ```` ```json ````
   block: `{"markdown_linker_mind_map": 1, "nodes": [...], "edges": [...]}`.
   - Page nodes: `id`, `title`, `type`, `path` (the Wiki.js URL).
   - Tag nodes: id `tag:<tag>`, so a tag never clashes with a page id.
   - Edges: `from`, `to`, `kind` (`linked` or `tag`).
   - Links to untracked pages are left out.
3. Run `markdown_linker mindmap --snippet` and paste its output into Wiki.js under
   **Administration → Theme → Code Injection → Head HTML Injection**, then **Apply**.
   You do this once; the viewer then redraws the page from the current JSON on every
   visit. Page bodies can't do this themselves, because Wiki.js strips `<script>` from
   page content. Head HTML isn't sanitized, which is also why only admins can edit it.
   The viewer only acts on a page that has the marker block, and only then loads
   vis-network (`9.1.9`, from jsDelivr).
4. Open the page. A toolbar switches between three views. Link to one directly with
   `#pages`, `#tag-hubs` or `#tag-index`.
   - **Pages**: every page and tag. Links between pages are arrows, and tags are
     dashed boxes.
     The **Show tags** checkbox hides the tags and lays out only the links between
     pages. Link to that state with `#pages-notags`.
   - **Tag hubs**: only tags and the pages that carry them. Each tag is sized by its
     page count and labelled `tag (n)`.
   - **Tag index**: an alphabetical list of tags. Each one expands to links to its
     pages.

   How to use it:
   - **Types:** pages are coloured by `type`. Click a type in the legend to hide or show
     it in every view. A hidden type is struck through, and **All types** turns every
     type back on. This needs `type:` set in front matter; until then, most pages are
     in one "untyped" chip.
   - **Search:** typing highlights every node whose name contains the text, and dims
     the rest. In Tag index, the matching text is marked. Press **Enter** to show
     *only* the matches. Clear the filter with the `Filter: "…" ✕` chip, with **Esc**,
     or by pressing Enter on an empty box.
   - **Hover** a node for its title, type and path.
   - **Click** a node to focus it and its neighbours. Click empty space to reset.
   - **Double-click** a page to open it.
   - **Updated:** pick after or before a day with the slider or the date box, then
     choose **Dim** or **Hide**. ✕ clears it. This uses each page's front-matter
     `date:`. Run `markdown_linker --validate-database` once after upgrading so the
     dates are stored.

## Code map

The linker is in `src/markdown_linker/`; the `mdpage` command (new, search, link)
is in `src/mdpage/` and uses it. Read `main.run` first, since it calls everything else
in order.

| Module | What it does |
|---|---|
| `main.py` | `run()` (the pipeline below), `RunOptions`, the `markdown_linker` CLI and its subcommand table. |
| `page_cli.py` | The `move`, `delete` and `mentions` commands: edit pages' text, then run over the pages touched. |
| `install.py` | `init` and `hook install`: write `.markdown_linker`, the pre-commit hook, the GitHub Action. |
| `page_type.py` | Pages with no `type:`: ask for one, apply `DEFAULT_TYPE`, or fail. |
| `dry_run.py` | The `--dry-run` report: pages and table rows a run would change. |
| `report.py` | `report`: broken links, orphans, case-twin tags, untyped pages (read-only). |
| `move.py` | `move` and `delete`: find and rewrite every link to a page, then move or delete it. |
| `mentions.py` | `mentions`: other pages' titles written but not linked; `--fix` links them. |
| `titles.py` | `PROPAGATE_TITLES`: link text equal to an old title gets the new one. |
| `tag_pages.py` | `TAG_PAGES_DIR`: one generated page per tag. |
| `export.py` | `mindmap --export`: the graph as json, dot, graphml or html. |
| `settings.py` | Where settings come from: `.markdown_linker`, the `config` table, defaults. Key checks, and `config set` / `unset` / `show`. |
| `hook.py` | `markdown_linker-hook`: the git pre-commit hook. |
| `book/` | `Book`: the pages open in this run. |
| `markdown/` | `Page`: one markdown file, with its links and its backlinks section. |
| `yaml/` | Front matter parsing and rendering, tag case, page `type`. |
| `sql/` | `SQLite` (a thin, identifier-checked wrapper), `PageDB` (every query), `schema.py` (tables and views). |
| `mind_map/` | Renders the `mind_map` view into the generated Wiki.js page (`MINDMAP_PAGE_LOC`); `cli.py` is the `mindmap` command. |
| `sync/` | Syncs links, `linkage` rows and backlinks sections (`sync_links.py`), and cleans up deleted pages (`cleanup.py`). |
| `utils/` | Path helpers: wiki-root paths, listing files, link status. |

### Glossary

- **page**: one markdown file (`Page`).
- **book**: the pages open in one run (`Book`).
- **pages_by_path**: the book's `{wiki path: Page}` dict.
- **sync_links**: make `linkage` and every backlinks section match the links on disk.
- **links_on_disk**: each open page's links as found on disk: `{page id: {link: title}}`.
- **links of deleted pages** (`remove_links_of_deleted_pages`): every `linkage` row owned by, or pointing at, a deleted page.
- **wiki path**: a path from the wiki root, starting with `/` (`/not/ted.md`).

### Tables and views

- **`md_tracker`**: one row per page. Holds its id, path, title, tags, type, and link
  and backlink counts.
- **`linkage`**: one row per link written in a file, for both normal links and
  backlinks. `source_id` is always the page whose file holds the link text. The
  comment in `sql/schema.py` has a worked example.
- **`page_tag`**: one row per page and tag.
- **`config`**: settings (`config set --in-db`), `LAST_RUN` and `LAST_UPDATE`.
- **`mind_map`** (view): page → page (`link_type = 'linked'`) and page → tag
  (`'tag'`) edges, with titles, types, paths and tags of both ends.

### Pipeline (`main.run`)

1. `select_files`: decide which pages to open (all pages, `FILES`, or only changed
   pages with `--change-only`).
2. `book.populate`: open those pages and parse their front matter. Pages with bad
   YAML are skipped.
3. `book.check_ids`: stop before changing anything if two pages share an id.
4. `validate_book` (`--validate-database` only): forget pages that are gone from disk.
5. `remove_links_of_deleted_pages`, then `remove_md` (`--deleted`). It runs first because
   it finds a deleted page's links through the page's `md_tracker` row.
6. `book.validate`: bring `md_tracker` and `page_tag` in line with the open pages.
7. `sync_links`: in three passes, record the backlinks already in files, plan the
   differences, then apply them.
8. `book.validate` again: refresh the link counts after `sync_links`.
9. `book.save_updates`: write the changed pages, unless it's a dry run. Then
   `write_mind_map` (only with `MINDMAP_PAGE_LOC`): rewrite the mind map page if the
   graph changed. `Book` never opens that page, so it never gets an id or backlinks.
10. `stamp_last_update` and `commit`: these run last, so the files just written are not
    newer than `LAST_UPDATE`.

To debug a run, start with `--dry-run`. Then query the DB with `sqlite3`, for example
`select * from linkage where source_id = '<id>'`.

## Development

```bash
./install.sh --dev
.venv/bin/pytest --cov=src --cov-report=term-missing
```
