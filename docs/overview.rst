Overview
========

The map of these docs: what's installed, which page answers which
question, and where every option is defined. Read this first, then go
straight to the page you need.

Every command and subcommand on one page: :doc:`commands`.

What it does
------------

``markdown_linker`` keeps a folder of markdown pages (a `Wiki.js`_ wiki, or
any folder) cross-linked. When page A links to page B, B gets a
``# Backlinks`` section listing A. Link state lives in a SQLite database, so
it also reports broken links, moves and deletes pages safely, finds titles
written but not linked, writes tag pages, and draws a mind map (in Wiki.js,
or exported to a file).
``mdpage`` makes, finds and links pages.

.. _Wiki.js: https://js.wiki

Commands
--------

.. list-table::
   :header-rows: 1
   :widths: 34 46 20

   * - Command
     - What it does
     - Page
   * - ``markdown_linker init``
     - Write ``.markdown_linker``, install the hook, run once.
     - :doc:`git_hook`
   * - ``markdown_linker hook install [--github-action]``
     - Install the pre-commit hook, or a GitHub Action for Wiki.js edits.
     - :doc:`git_hook`
   * - ``markdown_linker [run] [FILES]``
     - Read pages, write backlinks sections, update the database.
     - :doc:`running`
   * - ``markdown_linker config get|set|unset|show``
     - Read or change settings in ``.markdown_linker`` (or, with
       ``--in-db``, the database).
     - :doc:`configuration`
   * - ``markdown_linker --dry-run``
     - Show what a run would change.
     - :doc:`dry_run`
   * - ``markdown_linker mindmap``
     - Write the mind map page now, print its Wiki.js viewer
       (``--snippet``), or export the graph (``--export``).
     - :doc:`mind_map`
   * - ``markdown_linker report``
     - List broken links, orphans, tag case twins, untyped pages.
     - :doc:`maintenance`
   * - ``markdown_linker move OLD NEW``
     - Move a page and rewrite links to it.
     - :doc:`maintenance`
   * - ``markdown_linker delete PAGE``
     - Delete a page; list, or ``--unlink``, the links to it.
     - :doc:`maintenance`
   * - ``markdown_linker mentions``
     - List (or ``--fix``) other pages' titles written but not linked.
     - :doc:`maintenance`
   * - ``markdown_linker-hook``
     - Git pre-commit hook.
     - :doc:`git_hook`
   * - ``mdpage new``
     - Write a page from a template.
     - :doc:`mdpage`
   * - ``mdpage search``
     - Find pages by title, tags or text.
     - :doc:`mdpage`
   * - ``mdpage link``
     - Print a markdown link to a page.
     - :doc:`mdpage`


I want to…
----------

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Task
     - Go to
   * - install and set up a wiki
     - :doc:`quickstart`
   * - see what a run would change
     - :doc:`dry_run`
   * - run on some pages, or all of them
     - :doc:`running`
   * - store a setting, or see every setting
     - :doc:`configuration`
   * - know what gets added to a page
     - :doc:`concepts`
   * - give pages a type, or require one
     - :doc:`types`
   * - update backlinks on every commit
     - :doc:`git_hook`
   * - update backlinks for pages edited in Wiki.js
     - :doc:`git_hook` (Edits made in Wiki.js)
   * - move or rename a page
     - :doc:`maintenance` (``move``)
   * - delete a page, and unlink the links to it
     - :doc:`maintenance` (``delete``)
   * - link pages whose titles I wrote but didn't link
     - :doc:`maintenance` (``mentions``)
   * - rename link text when a page's title changes
     - :doc:`configuration` (``PROPAGATE_TITLES``)
   * - show where each backlink comes from, or group backlinks by type
     - :doc:`configuration` (``BACKLINK_CONTEXT``,
       ``BACKLINK_GROUP_BY_TYPE``)
   * - get a page per tag
     - :doc:`configuration` (``TAG_PAGES_DIR``)
   * - fail a CI job on broken links (``report --fail-on``)
     - :doc:`maintenance` (``report``)
   * - use my own templates for new pages
     - :doc:`mdpage` (Body templates)
   * - find broken links and orphan pages
     - :doc:`maintenance` (``report``)
   * - draw the wiki as a graph in Wiki.js
     - :doc:`mind_map`
   * - see the graph without Wiki.js, or in Gephi / Graphviz
     - :doc:`mind_map` (Export)
   * - create a page from a template
     - :doc:`mdpage` (``new``)
   * - search pages, or script a search (JSON)
     - :doc:`mdpage` (``search``)
   * - fix "skipping page with invalid front matter"
     - :doc:`concepts` (Front matter)
   * - fix exit code 3 (no type)
     - :doc:`types`
   * - find out what a table or column holds
     - :doc:`internals`
   * - call it from Python
     - each page's *Python* section, and :doc:`api`
   * - change the code
     - :doc:`internals`


Option index
------------

Every command-line option and setting, and the page with its full entry
(type, default, meaning).

markdown_linker
~~~~~~~~~~~~~~~

.. list-table::
   :header-rows: 1
   :widths: 60 40

   * - Option
     - Defined in
   * - ``FILES``
     - :doc:`running`
   * - ``--root``
     - :doc:`running`
   * - ``--db``
     - :doc:`running`
   * - ``--validate-database``
     - :doc:`running`
   * - ``--deleted``
     - :doc:`running`
   * - ``--types``
     - :doc:`running`
   * - ``--change-only`` / ``--no-change-only``
     - :doc:`running`
   * - ``--tag-case``
     - :doc:`running`
   * - ``--default-type``
     - :doc:`types`
   * - ``--type-check`` / ``--no-type-check``
     - :doc:`types`
   * - ``--dry-run``
     - :doc:`dry_run`
   * - ``-q``, ``--quiet``
     - :doc:`running`
   * - ``-h``, ``--help``
     - :doc:`running`


markdown_linker init / hook / config / mindmap / report / move / delete / mentions
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. list-table::
   :header-rows: 1
   :widths: 60 40

   * - Option
     - Defined in
   * - ``config get KEY``, ``config set KEY=VALUE``, ``config unset KEY``,
       ``config show``, ``--in-db``, ``--db``, ``-h``
     - :doc:`configuration`
   * - ``mindmap``, ``--page-loc``, ``--snippet``, ``-e`` / ``--export``,
       ``-o`` / ``--output``, ``--root``, ``--db``, ``--dry-run``, ``-q``,
       ``-h``
     - :doc:`mind_map`
   * - removed: ``--config``, ``--del-config``, ``--wikijs-snippet``,
       ``--MINDMAP_PAGE_LOC``, ``--mindmap-page-loc``,
       ``--ignore-type-check``, the ``snippet`` and ``export`` commands
     - :doc:`running` (Removed flags)
   * - ``report --db``, ``--json``, ``--fail-on``, ``--refresh``, ``-h``
     - :doc:`maintenance`
   * - ``move OLD NEW``, ``--root``, ``--db``, ``--dry-run``, ``-q``, ``-h``
     - :doc:`maintenance`
   * - ``delete PAGE``, ``--unlink``, ``--root``, ``--db``, ``--dry-run``,
       ``-q``, ``-h``
     - :doc:`maintenance`
   * - ``mentions``, ``--fix``, ``--min-length``, ``--root``, ``--db``,
       ``-q``, ``-h``
     - :doc:`maintenance`
   * - ``init``, ``--root``, ``--db``, ``--no-hook``, ``--no-run``,
       ``--force``, ``-h``
     - :doc:`git_hook`
   * - ``hook install``, ``--github-action``, ``--force``, ``-h``
     - :doc:`git_hook`
   * - ``markdown_linker-hook -q``, ``-h``
     - :doc:`git_hook`


mdpage
~~~~~~

.. list-table::
   :header-rows: 1
   :widths: 60 40

   * - Option
     - Defined in
   * - ``new LOCATION``, ``--title``, ``--tags``, ``--type``, ``--citation``, ``--lock`` / ``--no-lock``, ``--backlink`` / ``--no-backlink``, ``--force``, ``-N`` / ``--no-open``
     - :doc:`mdpage`
   * - ``search [LOCATION] TERM``, ``-t`` / ``--title``, ``-g`` / ``--tags``, ``-b`` / ``--body``, ``-a`` / ``--all``, ``--root``, ``--db``, ``--json``, ``--paths``
     - :doc:`mdpage`
   * - ``link MD_FILE``, ``--root``
     - :doc:`mdpage`
   * - ``-h``, ``--help`` (every subcommand)
     - :doc:`mdpage`


Settings (``.markdown_linker`` keys)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. list-table::
   :header-rows: 1
   :widths: 30 30 40

   * - Key
     - Flag
     - Defined in
   * - ``SQLITE_DB_PATH``
     - ``--db``
     - :ref:`cfg-db`
   * - ``ROOT_DIR``
     - ``--root``
     - :ref:`cfg-root-dir`
   * - ``BACKLINK_FILE_TYPES``
     - ``--types``
     - :ref:`cfg-types`
   * - ``CHANGE_ONLY``
     - ``--change-only``
     - :ref:`cfg-change-only`
   * - ``TAG_CASE``
     - ``--tag-case``
     - :ref:`cfg-tag-case`
   * - ``PAGE_TYPES``
     - none
     - :ref:`cfg-page-types`
   * - ``EXTRA_PAGE_TYPES``
     - none
     - :ref:`cfg-extra-page-types`
   * - ``DEFAULT_TYPE``
     - ``--default-type``
     - :ref:`cfg-default-type`
   * - ``TYPE_CHECK``
     - ``--type-check``
     - :ref:`cfg-type-check`
   * - ``MINDMAP_PAGE_LOC``
     - none (``mindmap --page-loc`` writes it once)
     - :ref:`cfg-mindmap`
   * - ``TEMPLATES_DIR``
     - none (``mdpage new`` only)
     - :ref:`cfg-templates-dir`
   * - ``PROPAGATE_TITLES``
     - none
     - :ref:`cfg-propagate-titles`
   * - ``BACKLINK_CONTEXT``
     - none
     - :ref:`cfg-backlink-context`
   * - ``BACKLINK_GROUP_BY_TYPE``
     - none
     - :ref:`cfg-backlink-group-by-type`
   * - ``TAG_PAGES_DIR``
     - none
     - :ref:`cfg-tag-pages-dir`
   * - ``LAST_UPDATE``, ``LAST_RUN``
     - none (written by every run)
     - :doc:`configuration` (Reserved keys)


Precedence, first match wins: flag, ``.markdown_linker``, the database's
``config`` table, the default. Unknown keys are errors.

Exit codes
----------

.. list-table::
   :header-rows: 1
   :widths: 8 62 30

   * - Code
     - Meaning
     - Commands
   * - 0
     - Success. ``mdpage search``: at least one match.
     - all
   * - 1
     - Settings error, missing database, bad ``move`` paths, unstaged edits (hook). ``mdpage``: an error, or no search match.
     - all
   * - 2
     - Bad arguments. ``markdown_linker`` and the hook: two pages share an ``id``.
     - all
   * - 3
     - Pages without a type and no terminal to ask. Nothing was changed.
     - ``markdown_linker``, the hook
   * - 4
     - A ``--fail-on`` check found something.
     - ``markdown_linker report``


Files and terms
---------------

``.markdown_linker``
   YAML settings file, found by walking up from the current folder.
   :doc:`configuration`. (Before the rename it was ``.backlinks``; that
   name is now an error asking you to rename it.)
The database
   SQLite file at ``SQLITE_DB_PATH``. Tables ``md_tracker``, ``linkage``,
   ``page_tag``, ``config``; view ``mind_map``. :doc:`internals`.
Wiki path
   A path from the wiki root starting with ``/``: ``/Food/Cake.md``. Used by
   links, ``FILES``, ``--deleted``, the database. :doc:`concepts`.
Front matter
   The YAML block at the top of a page. The tool adds ``id``,
   ``backlink``, ``lock``, ``type`` and ``date``. :doc:`concepts`.
``# Backlinks`` section
   The only part of a page body the tool writes. :doc:`concepts`.
Page type
   ``type:`` in front matter, one of ``PAGE_TYPES``. :doc:`types`.
Mind map page
   Generated page at ``MINDMAP_PAGE_LOC``, id
   ``markdown_linker-mind-map``. :doc:`mind_map`.
Tag page
   Generated page per tag in ``TAG_PAGES_DIR``, id
   ``markdown_linker-tag-<slug>``. Pages with a ``markdown_linker-`` id
   are never read as wiki pages. :ref:`cfg-tag-pages-dir`.
