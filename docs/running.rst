Running markdown_linker
=======================

``markdown_linker`` (no subcommand, or ``markdown_linker run``) is the main
command; the two are the same. It reads pages,
records their links in the database, and writes a ``# Backlinks`` section
into every page that something links to. The code is ``run()`` in
``src/markdown_linker/pipeline/run.py``; the flags are parsed by ``cli()`` in
``src/markdown_linker/commands/cli.py``. Both are also importable from
``markdown_linker.main``.

The other commands are on their own pages: ``init`` and ``hook install``
in :doc:`git_hook`, ``config`` in
:doc:`configuration`, ``mindmap`` in :doc:`mind_map`, ``report``,
``move``, ``delete`` and ``mentions`` in :doc:`maintenance`, the hook in :doc:`git_hook`, and ``mdpage``
in :doc:`mdpage`. :doc:`commands` lists them all.

Example
-------

The example wiki in ``wiki/``: ``alpha.md`` and ``beta.md`` at the root, and
the folders ``Food`` (``Cookies.md``, ``Cake.md``), ``Books``
(``pride and prejudice.md``, ``Stranger in a Strange Land.md``) and ``Cars``
(``honda.md``, ``chevy.md``). ``.markdown_linker`` is in the folder that
holds ``wiki/``:

.. code-block:: yaml

   SQLITE_DB_PATH: wiki.db
   ROOT_DIR: wiki

.. code-block:: text

   $ markdown_linker --default-type note
   INFO markdown_linker.book.book: updated /Books/Stranger in a Strange Land.md
   INFO markdown_linker.book.book: updated /Books/pride and prejudice.md
   INFO markdown_linker.book.book: updated /Cars/chevy.md
   INFO markdown_linker.book.book: updated /Cars/honda.md
   INFO markdown_linker.book.book: updated /Food/Cake.md
   INFO markdown_linker.book.book: updated /Food/Cookies.md
   INFO markdown_linker.book.book: updated /alpha.md
   INFO markdown_linker.book.book: updated /beta.md
   INFO markdown_linker.main: updated 8 page(s): +7 backlinks, -0 removed, 3 re-typed, 0 skipped

``beta.md`` afterwards (``id`` and ``date`` vary). Alpha links to it, so it
has a backlink; it had no ``type``, so it got ``note``:

.. code-block:: markdown

   ---
   title: Beta
   tags: intro
   id: e7e15701b5254d79a33a9df649b44908
   backlink: true
   lock: false
   type: note
   date: 2026-12-28T18:28:13.136Z
   ---
   Short sentences. Back to [[alpha]].

   # Backlinks

   - [Alpha](/alpha.md)

Run it again and nothing changes:

.. code-block:: text

   $ markdown_linker
   INFO markdown_linker.main: updated 0 page(s): +0 backlinks, -0 removed, 0 re-typed, 0 skipped

Every option
------------

Every run flag in one call, after ``wiki/Cars/chevy.md`` was deleted by
hand. ``--dry-run`` keeps it from writing anything; ``-q`` hides the INFO
lines, but the dry-run report still prints:

.. code-block:: text

   $ markdown_linker /Food/Cookies.md --root wiki --db wiki.db \
         --deleted /Cars/chevy.md --types .md --no-change-only \
         --tag-case lower --default-type note --dry-run -q
   DRY RUN: no pages written, no database changes kept.

   Pages: 1 would change
     /Food/Cookies.md
       ~ front matter  tags "['food', 'Baking']" -> "['food', 'baking']"
       ~ front matter  date "2026-12-28T18:25:06.875Z" -> "2026-12-28T18:28:18.008Z"

   Tables: 7 rows would change
     md_tracker
       update  unique_id=e9bc48857e854373814f88fa20fcfbaf  tags food, Baking -> food, baking  ...
       delete  unique_id=2d817a3085704bac988089002be81133  file_path=/Cars/chevy.md  title=Chevy  ...
     ...

``--validate-database`` was left out of that call because it reads every
page, which overrides both ``FILES`` and ``--change-only``.
``--type-check`` was left out because the example sets ``--default-type``,
which types every page without asking anyway.

.. list-table::
   :header-rows: 1
   :widths: 28 22 14 36

   * - Option
     - Type
     - Default
     - Meaning
   * - ``FILES``
     - zero or more file paths or wiki paths
     - every page
     - The pages to read. A path that exists from the current folder, under
       ``ROOT_DIR``, is a file path (``wiki/Food/Cake.md``); anything else
       is a wiki path, measured from ``ROOT_DIR`` (``/Food/Cake.md``). Pages that
       need a new backlink are read too.
   * - ``--root``
     - path
     - ``ROOT_DIR``
     - Wiki root: the folder ``/`` means in a link. See
       :ref:`ROOT_DIR <cfg-root-dir>`.
   * - ``--db``
     - path
     - ``SQLITE_DB_PATH``
     - Database file. Created on first use. See
       :ref:`SQLITE_DB_PATH <cfg-db>`.
   * - ``--validate-database``
     - flag
     - off
     - Read every page and forget pages no longer on disk. Use it for the
       first run and after changes made outside the hook.
   * - ``--deleted``
     - one or more file paths or wiki paths
     - none
     - Pages deleted or moved away (old paths). Their links, and the
       backlinks they gave other pages, are removed. A path whose folder
       still exists under ``ROOT_DIR`` counts as a file path.
   * - ``--types``
     - one or more suffixes
     - ``.md``
     - File types that may receive a backlinks section. See
       :ref:`BACKLINK_FILE_TYPES <cfg-types>`.
   * - ``--change-only`` / ``--no-change-only``
     - flag
     - not given
     - Only read pages modified since the last run, or turn that off for
       this run over ``.markdown_linker`` and the database. See
       :ref:`CHANGE_ONLY <cfg-change-only>`.
   * - ``--tag-case``
     - ``keep`` / ``lower`` / ``upper`` / ``proper``
     - ``keep``
     - Recase tags. See :ref:`TAG_CASE <cfg-tag-case>`.
   * - ``--default-type``
     - string, one of ``PAGE_TYPES``
     - none
     - Give untyped pages this type without asking. See :doc:`types`.
   * - ``--type-check`` / ``--no-type-check``
     - flag
     - not given (``TYPE_CHECK``, ``false``)
     - Ask for a type on untyped pages (stop with exit 3 if there's no
       terminal), or turn that off for this run. See
       :ref:`TYPE_CHECK <cfg-type-check>`.
   * - ``--dry-run``
     - flag
     - off
     - Write nothing (no pages, no database, not even a new database
       file); print what would change. See :doc:`dry_run`.
   * - ``-q``, ``--quiet``
     - flag
     - off
     - Only print warnings and errors. Reports, errors and the
       skipped-pages warning still print.
   * - ``-h``, ``--help``
     - flag
     -
     - Print the help (below), then exit.

Flags that override a setting win over ``.markdown_linker`` and the database
for that run only. :doc:`configuration` explains the order.

Which pages a run reads
-----------------------

=================================  =============================================
Call                               Pages read
=================================  =============================================
``markdown_linker``                every page under ``ROOT_DIR``
``markdown_linker /Food/Cake.md``  ``/Food/Cake.md``, plus pages it must add a
                                   backlink to or remove one from
``--change-only``                  pages modified since ``LAST_UPDATE``
``--validate-database``            every page; also forgets pages gone from disk
``--deleted /Cars/chevy.md``       no extra pages; drops ``/Cars/chevy.md``'s
                                   links
=================================  =============================================

Hidden folders (``.git``) are skipped. ``.html`` files are read only if
``.html`` is in ``--types``.

What a run writes
-----------------

* A page is written only if its text changes. When it is, ``date:`` is set
  to the time of the run.
* Missing front-matter keys are added (``id``, ``backlink``, ``lock``, and
  ``type`` when one is given). Keys already there are kept as written.
  :doc:`concepts` lists them.
* The ``# Backlinks`` section is added, updated or removed. The rest of the
  body is never touched.
* Locked pages (``lock: true``) are never written.
* The mind map page, if ``MINDMAP_PAGE_LOC`` is set and the graph changed.
* The database, in one transaction committed at the end. ``LAST_UPDATE``
  and ``LAST_RUN`` in the ``config`` table record when the run happened and
  what it was asked to do.

Output
------

Every written page logs ``updated`` and its path (``updated /beta.md``). The run ends with one summary
line (``would update`` in a dry run):

.. code-block:: text

   INFO markdown_linker.main: updated 8 page(s): +7 backlinks, -0 removed, 3 re-typed, 0 skipped

======================  ====================================================
Part                    Meaning
======================  ====================================================
``updated N page(s)``   files written, including the mind map page
``+A backlinks``        backlink lines added across all pages
``-R removed``          backlink lines removed
``T re-typed``          pages whose ``type:`` was set or changed
``S skipped``           pages not read: broken front matter, or not UTF-8
======================  ====================================================

If any page was skipped, a WARNING follows (shown even with ``-q``):

.. code-block:: text

   WARNING markdown_linker.book.book: skipping page with invalid front matter: /Cars/chevy.md: while parsing a flow sequence
   ...
   WARNING markdown_linker.main: 1 page(s) skipped (see warnings above)

A file that isn't UTF-8 is skipped the same way, and so are its database
rows: they are left as they were.

.. code-block:: text

   WARNING markdown_linker.book.book: skipping page that isn't UTF-8: /Cars/honda.md: 'utf-8' codec can't decode byte 0xe9 in position 24: invalid continuation byte

Logs go to stderr. The dry-run report goes to stdout.

.. _storing-settings:

Storing settings
----------------

``markdown_linker config`` reads and changes settings without a run: ``set``
and ``unset`` write ``.markdown_linker`` (or, with ``--in-db``, the
database's ``config`` table), ``get`` and ``show`` print them. Each value is
checked first; a bad one, or an unknown key, writes nothing.

.. code-block:: text

   $ markdown_linker config set TAG_CASE=lower DEFAULT_TYPE=note
   INFO markdown_linker.settings: stored TAG_CASE = 'lower' in ~/.markdown_linker
   INFO markdown_linker.settings: stored DEFAULT_TYPE = 'note' in ~/.markdown_linker

   $ markdown_linker config set TAG_CASE=shouty
   ERROR markdown_linker.main: TAG_CASE must be one of keep, lower, upper, proper

   $ markdown_linker config unset TAG_CASE DEFAULT_TYPE
   INFO markdown_linker.settings: deleted TAG_CASE
   INFO markdown_linker.settings: deleted DEFAULT_TYPE

Every key, its type, and the full set of ``config`` commands are in
:doc:`configuration`.

Removed flags
-------------

These flags and commands were replaced by subcommands or new flags. Using
one exits with code 2 and names its replacement; nothing is read or
written.

==========================  ================================================
Removed                     Use
==========================  ================================================
``--config K=V``            ``markdown_linker config set --in-db K=V``
``--del-config K``          ``markdown_linker config unset --in-db K``
``--wikijs-snippet``        ``markdown_linker mindmap --snippet``
``--MINDMAP_PAGE_LOC``      ``markdown_linker mindmap --page-loc PATH``
                            (once), or ``config set MINDMAP_PAGE_LOC=PATH``
``--mindmap-page-loc``      the same
``snippet`` (command)       ``markdown_linker mindmap --snippet``
``export`` (command)        ``markdown_linker mindmap --export [FORMAT]``
``--ignore-type-check``     ``--no-type-check`` (or nothing: it's the default)
``--no-ignore-type-check``  ``--type-check``
==========================  ================================================

.. code-block:: text

   $ markdown_linker --config TAG_CASE=lower
   ERROR markdown_linker.main: --config was removed: use markdown_linker config set --in-db KEY=VALUE

.. _exit-codes:

Exit codes
----------

====  =======================================================================
Code  Meaning
====  =======================================================================
0     Done (also for ``config`` and ``mindmap``).
1     Settings error: no database path, a bad value, an unknown or reserved
      key, or an old ``.backlinks`` file that needs renaming. Also a
      database that can't be opened (``can't open database ~/wiki.db: file is
      not a database``); a missing folder is never created.
2     Two pages share an ``id`` (nothing was changed), bad arguments, or a
      removed flag.
3     Pages have no type and there's no terminal to ask (nothing was
      changed). See :doc:`types`.
4     ``report --fail-on``: a chosen check found something. See
      :doc:`maintenance`.
====  =======================================================================

Python
------

.. code-block:: python

   from markdown_linker.main import RunOptions, run

   from pathlib import Path

   written = run(
       Path("wiki").resolve(),         # ROOT_DIR
       Path("wiki.db").resolve(),      # database (must be absolute)
       RunOptions(markdown_list=("/alpha.md",), default_type="note"),
   )
   # on the fresh example wiki:
   # ['/alpha.md', '/beta.md', '/Books/pride and prejudice.md']
   # written: wiki paths of the pages written (or, with dry_run=True,
   # that would be)

* ``RunOptions`` is a frozen dataclass with one field per run flag or
  setting: ``markdown_list``, ``validate_database``, ``deleted_list``,
  ``backlink_file_types``, ``dry_run``, ``change_only``, ``tag_case``,
  ``page_types``, ``mindmap_page_loc``, ``default_type``, ``type_check``,
  ``propagate_titles``, ``backlink_context``, ``backlink_group_by_type``,
  ``tag_pages_dir``.
  ``markdown_list`` and ``deleted_list`` take wiki paths, or absolute
  file paths under the root.
* ``main.options_from(settings, **flags)`` builds one from resolved
  settings (``settings.load_settings``), then applies ``flags``.
* ``run`` raises ``DuplicateIdError`` (exit 2) and ``MissingTypeError``
  (exit 3) before changing anything, and ``markdown_linker.sql.DatabaseError``
  (exit 1) if the database can't be opened.
* Called from Python, ``run`` never prompts. With ``type_check=True`` and
  no ``default_type``, untyped pages raise ``MissingTypeError`` unless you
  pass ``ask=`` (a function that returns a type or None per page).

Generated reference
-------------------

``markdown_linker --help`` (same as ``markdown_linker run --help``),
generated from the code on every docs build:

.. literalinclude:: _generated/help.txt
   :language: text
