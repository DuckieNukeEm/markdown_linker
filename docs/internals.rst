How the code works
==================

Everything is in ``src/markdown_linker/`` (``mdpage`` is in ``src/mdpage/``
and imports from it). Start with ``main.run``: it calls the rest in order, and reading it top to bottom is the fastest way in.

Code map
--------

=================  ==========================================================
Module             What it does
=================  ==========================================================
``main.py``        ``run()`` (the pipeline below), ``RunOptions``, the CLI
                   and its subcommands (``init``, ``hook``, ``config``,
                   ``report``).
``page_cli.py``    ``move``, ``delete`` and ``mentions``: their command
                   lines and follow-up runs. Loaded late by ``main``,
                   because it imports ``run`` from there.
``install.py``     ``init`` and ``hook install``: write ``.markdown_linker``,
                   the hook, the GitHub Action (``templates/``).
``settings.py``    Where settings come from, key checks, ``config``
                   set/unset/show, the help text.
``hook.py``        ``markdown_linker-hook``, the git pre-commit hook.
``book/``          ``Book``: the pages open in this run.
``markdown/``      ``Page``: one file, its links and its backlinks section.
                   ``links.py`` finds every link form (inline, wiki,
                   reference) with its position.
``yaml/``          Front matter: parse, render, tag case, ``type``.
``page_type.py``   The missing-type check: prompt, default, or fail.
``weave/``         Makes links, ``linkage`` rows and backlinks sections
                   agree. ``cleanup.py`` handles deleted pages,
                   ``decorate.py`` the ``BACKLINK_CONTEXT`` and
                   ``BACKLINK_GROUP_BY_TYPE`` section layouts.
``sql/``           ``SQLite`` (thin wrapper), ``PageDB`` (every query),
                   ``schema.py`` (tables and views).
``dry_run.py``     Snapshots and diffs for ``--dry-run``.
``report.py``      ``markdown_linker report``: four SQL checks.
``move.py``        ``move`` and ``delete``: ``edit_links`` applies an edit to
                   every link to one page (also used by ``titles.py``);
                   ``read_wiki`` scans every page.
``mentions.py``    ``markdown_linker mentions``: titles written but not
                   linked.
``titles.py``      ``PROPAGATE_TITLES``: retitle links to a renamed page.
``tag_pages.py``   ``TAG_PAGES_DIR``: write and clean up tag pages.
``export.py``      ``mindmap --export``: the mind map graph as json, dot,
                   graphml or a standalone html page.
``mind_map/``      Writes the mind map page; holds the Wiki.js viewer.
                   ``cli.py`` is ``markdown_linker mindmap``.
``utils/``         Path helpers, and ``resolve_link``: turns any link as
                   written into a wiki path (``build_index`` for
                   wikilinks).
=================  ==========================================================

Words you'll see in the code
----------------------------

*wiki path*
   A path from the wiki root starting with ``/`` (``/notes/beta.md``). Paths
   are stored this way; absolute paths are only built when a file is opened.
*book*, *binding*
   The pages open in one run, and its ``{wiki path: Page}`` dict.
*weave*
   Making ``linkage`` and every backlinks section match the links on disk.
*strand*
   Every ``linkage`` row owned by, or pointing at, a deleted page.

The pipeline
------------

``run()`` does this, in this order, inside one database transaction:

1. Record this run's inputs in ``config`` under ``LAST_RUN``.
2. Pick the pages (``select_files``), open them (``book.populate``, which
   also resolves every link through ``resolve_link``), and stop if two
   share an id (``book.check_ids``).
3. Check page types (``_check_types``). It can stop the run, which is why it
   comes before anything is written.
4. With ``--validate-database``, forget pages that are gone from disk.
5. With ``--deleted``, remove the deleted pages' links (``remove_strand``),
   *then* their ``md_tracker`` rows (``remove_md``). The order matters: the
   links are found through those rows.
6. With ``BACKLINK_CONTEXT`` or ``BACKLINK_GROUP_BY_TYPE``, open every
   page the open pages link to (``open_link_targets``).
7. ``book.validate``: bring ``md_tracker`` and ``page_tag`` in line with the
   open pages. It returns the pages whose title changed; with
   ``PROPAGATE_TITLES``, ``propagate_titles`` retitles links to them.
8. ``weave``: record the backlinks already in files, work out what's
   missing or stale, then apply it. Then ``decorate_backlinks`` sets each
   section's context lines and type groups.
9. ``book.validate`` again, to refresh link counts.
10. Write the changed pages, then the generated pages that are turned on:
    the mind map, the tag pages (``_write_generated``).
11. Stamp ``LAST_UPDATE`` and commit. This is last, so no page written in
    this run is newer than the stamp, which ``--change-only`` depends on.

A dry run is the same run against an in-memory copy of the database
(``SQLite(path, in_memory=True)`` copies the file with ``sqlite3.backup``),
with no page writes and no step 10. Closing the copy throws every change
away; the file is never opened for writing. ``dry_run.py`` snapshots the
tables before and after, on the same connection, and diffs them. That's why
the report can say exactly which rows would change.

The database
------------

``md_tracker``
   One row per page: id, path, title, tags, type, ``edit_date`` (the
   front-matter ``date``, when the page was last saved), link and backlink
   counts.
``linkage``
   One row per link written in a file. That covers ordinary links and the
   lines in backlinks sections. A link row's ``context`` is the line the
   link is on, as plain text (``BACKLINK_CONTEXT``).
``page_tag``
   One row per page and tag.
``config``
   Settings, ``LAST_RUN`` and ``LAST_UPDATE``. Values are JSON.
``mind_map`` (view)
   Page→page and page→tag edges. Rebuilt every time the database is opened.

Schema changes
~~~~~~~~~~~~~~

There are no migration files. Every time ``SQLite`` opens a database it runs
``schema.py`` in this order, and each step is safe to repeat:

1. ``CREATE_STATEMENTS``: ``create table if not exists``.
2. ``MIGRATIONS``: ``(table, column, type)`` tuples; a missing column is
   added with ``alter table``. Add a tuple here for a new column.
   Today: ``md_tracker.type``, ``md_tracker.edit_date``,
   ``linkage.context``.
3. ``ID_MIGRATIONS``: row updates. Today: rename the mind map page's id
   from ``backlinks-mind-map`` (before the package rename) to
   ``markdown_linker-mind-map``. Kept on the caller's next commit.
4. ``VIEW_STATEMENTS``: drop and recreate the views, so they always match
   the code.

Read-only callers (``report``, ``mdpage search``, settings) use
``connect_read_only`` and skip all of this, so they see an old database as
it is until the next run.

The one rule worth memorising: **in** ``linkage``, ``source_id`` **is always
the page whose file contains the text.** If ``/a.md`` (id A) links to
``/b.md`` (id B), there are two rows:

==============  =========  =========================  ===========  ===========
row             source_id  source_to_target_link      target_id    is_backlink
==============  =========  =========================  ===========  ===========
A's link        A          ``/b.md``                  B            0
B's backlink    B          ``/a.md``                  A            1
==============  =========  =========================  ===========  ===========

The second row's source is B, because the line ``- [Alpha](/a.md)`` is in
B's file.

Debugging
---------

Run it with ``--dry-run`` first; most questions are answered there. Then look
in the database:

.. code-block:: bash

   sqlite3 .git/backlinks.db \
     "select * from linkage where source_id = '<page id>'"

``config.LAST_RUN`` shows exactly what the last run was asked to do.

Tests and lint
--------------

.. code-block:: bash

   ./install.sh --dev
   .venv/bin/pytest --cov=src --cov-report=term-missing
   .venv/bin/black --check src tests && .venv/bin/isort --check-only src tests
   .venv/bin/flake8 src tests

``tests/conftest.py`` turns the type check off for most tests, because their
pages have no ``type:``. Tests of the check itself use
``@pytest.mark.type_check_on``. ``tests/Wiki`` is a real wiki for trying
things by hand; it is its own git repository, so work on a copy.

Building these docs
-------------------

.. code-block:: bash

   .venv/bin/python -m pip install -e ".[docs]"
   .venv/bin/python -m sphinx -W -b html docs docs/_build/html

The ``-h`` output in :doc:`commands`, :doc:`running`, :doc:`git_hook` and
:doc:`mdpage` is generated from the code on every build (``docs/conf.py``). The pages are written by hand, so update them when behaviour
changes.
