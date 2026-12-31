"""``markdown_linker --help``: the text after the flag list (also shown by
the hook's ``--help``, and copied into the README)."""

import textwrap

from markdown_linker.yaml import DEFAULT_PAGE_TYPES

HELP_TEXT = """\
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
{DEFAULT_TYPES}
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
""".replace(
    "{DEFAULT_TYPES}",
    textwrap.fill(
        ", ".join(DEFAULT_PAGE_TYPES),
        76,
        initial_indent="    ",
        subsequent_indent="    ",
    ),
)
