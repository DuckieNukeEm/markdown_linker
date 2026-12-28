Running markdown_linker
=======================

``markdown_linker`` (no subcommand) is the main command. It reads pages,
records their links in the database, and writes a ``# Backlinks`` section
into every page that something links to. The code is ``run()`` in
``src/markdown_linker/main.py``; the flags are parsed by ``main.cli``.

The other commands are on their own pages: ``report`` and ``move`` in
:doc:`maintenance`, the hook in :doc:`git_hook`, and ``mdpage`` in
:doc:`mdpage`.

Example
-------

A wiki in ``w/`` with ``alpha.md`` linking to ``beta.md``, and a
``.markdown_linker`` in the current folder:

.. code-block:: yaml

   SQLITE_DB_PATH: wiki.db
   ROOT_DIR: w

.. code-block:: text

   $ markdown_linker --default-type note
   INFO markdown_linker.book.book: updated /alpha.md
   INFO markdown_linker.book.book: updated /beta.md
   INFO markdown_linker.main: updated 2 page(s): +1 backlinks, -0 removed, 2 re-typed, 0 skipped

``beta.md`` afterwards (``id`` and ``date`` vary):

.. code-block:: markdown

   ---
   title: Beta
   tags: writing
   id: f9fa8d2ab79247928f660017b49afa8a
   backlink: true
   lock: false
   type: note
   date: 2026-12-27T17:00:56.397Z
   ---
   Short sentences.

   # Backlinks

   - [Alpha](/alpha.md)

Run it again and nothing changes:

.. code-block:: text

   $ markdown_linker
   INFO markdown_linker.main: updated 0 page(s): +0 backlinks, -0 removed, 0 re-typed, 0 skipped

Every option
------------

Every run flag in one call. ``--dry-run`` keeps it from writing anything;
``-q`` hides the INFO lines, but the dry-run report still prints:

.. code-block:: text

   $ markdown_linker /gamma.md --root w --db wiki.db --deleted /old.md \
         --types .md --no-change-only --tag-case lower \
         --mindmap-page-loc Mind_Map.md --default-type note --dry-run -q
   DRY RUN: no pages written, no database changes kept.

   Pages: 4 would change
     /gamma.md
       ~ front matter  adds backlink, date, id, lock, type
       ~ front matter  tags "Writing" -> "writing"
     /alpha.md
       + backlink  [Gamma](/gamma.md)
       ...
     /Mind_Map.md
       ~ mind map regenerated

   Tables: 8 rows would change
     ...

``--validate-database`` was left out of that call because it reads every
page, which overrides both ``FILES`` and ``--change-only``. The flags that
store settings and then exit (``--config``, ``--del-config``) and
``--wikijs-snippet`` are shown further down.

.. list-table::
   :header-rows: 1
   :widths: 28 22 14 36

   * - Option
     - Type
     - Default
     - Meaning
   * - ``FILES``
     - zero or more wiki paths
     - every page
     - The pages to read, measured from ``ROOT_DIR``: ``/notes/a.md``. *Not*
       relative to the current folder. Pages that need a new backlink are
       read too.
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
     - one or more wiki paths
     - none
     - Pages deleted or moved away (old paths). Their links, and the
       backlinks they gave other pages, are removed.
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
   * - ``--mindmap-page-loc``, ``--MINDMAP_PAGE_LOC``
     - ``.md`` path from ``ROOT_DIR``
     - none
     - Write the mind map page there. See :doc:`mind_map`.
   * - ``--default-type``
     - string, one of ``PAGE_TYPES``
     - none
     - Give untyped pages this type without asking. Not with
       ``--ignore-type-check``. See :doc:`types`.
   * - ``--ignore-type-check`` / ``--no-ignore-type-check``
     - flag
     - not given
     - Leave untyped pages alone, or turn that off for this run. Not with
       ``--default-type``. See :doc:`types`.
   * - ``--dry-run``
     - flag
     - off
     - Write nothing (no pages, no database, not even a new database
       file); print what would change. See :doc:`dry_run`.
   * - ``--wikijs-snippet``
     - flag
     - off
     - Print the mind map viewer for Wiki.js, then exit. Needs no database.
   * - ``--config``
     - one or more ``KEY=VALUE``
     - none
     - Store settings in the database, then exit. See
       :doc:`configuration`.
   * - ``--del-config``
     - one or more keys
     - none
     - Delete stored settings, then exit.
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

===========================  ===============================================
Call                         Pages read
===========================  ===============================================
``markdown_linker``          every page under ``ROOT_DIR``
``markdown_linker /a.md``    ``/a.md``, plus pages it must add a backlink to
                             or remove one from
``--change-only``            pages modified since ``LAST_UPDATE``
``--validate-database``      every page; also forgets pages gone from disk
``--deleted /old.md``        no extra pages; drops ``/old.md``'s links
===========================  ===============================================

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

Every written page logs ``updated /path.md``. The run ends with one summary
line (``would update`` in a dry run):

.. code-block:: text

   INFO markdown_linker.main: updated 3 page(s): +2 backlinks, -0 removed, 1 re-typed, 0 skipped

======================  ====================================================
Part                    Meaning
======================  ====================================================
``updated N page(s)``   files written, including the mind map page
``+A backlinks``        backlink lines added across all pages
``-R removed``          backlink lines removed
``T re-typed``          pages whose ``type:`` was set or changed
``S skipped``           pages not read because their front matter is broken
======================  ====================================================

If any page was skipped, a WARNING follows (shown even with ``-q``):

.. code-block:: text

   WARNING markdown_linker.book.book: skipping page with invalid front matter: /SlipBox/x.md: ...
   WARNING markdown_linker.main: 1 page(s) skipped (see warnings above)

Logs go to stderr. The dry-run report goes to stdout.

.. _storing-settings:

Storing settings
----------------

``--config`` and ``--del-config`` change the ``config`` table and exit
without a run. Each value is checked first; a bad one stores nothing.

.. code-block:: text

   $ markdown_linker --config TAG_CASE=lower DEFAULT_TYPE=note
   INFO markdown_linker.settings: stored TAG_CASE = 'lower'
   INFO markdown_linker.settings: stored DEFAULT_TYPE = 'note'

   $ markdown_linker --config TAG_CASE=shouty
   ERROR markdown_linker.main: TAG_CASE must be one of keep, lower, upper, proper

   $ markdown_linker --del-config TAG_CASE DEFAULT_TYPE
   INFO markdown_linker.settings: deleted TAG_CASE
   INFO markdown_linker.settings: deleted DEFAULT_TYPE

Every key and its type are in :doc:`configuration`.

.. _exit-codes:

Exit codes
----------

====  =======================================================================
Code  Meaning
====  =======================================================================
0     Done (also for ``--config``, ``--del-config``, ``--wikijs-snippet``).
1     Settings error: no database path, a bad value, a reserved key, or an
      old ``.backlinks`` file that needs renaming.
2     Two pages share an ``id`` (nothing was changed), or bad arguments.
3     Pages have no type and there's no terminal to ask (nothing was
      changed). See :doc:`types`.
====  =======================================================================

Python
------

.. code-block:: python

   from markdown_linker.main import RunOptions, run

   written = run(
       "/srv/wiki",                      # ROOT_DIR
       "/srv/wiki/.git/backlinks.db",    # database
       RunOptions(markdown_list=("/a.md",), default_type="note"),
   )
   # written: wiki paths of the pages written (or, with dry_run=True,
   # that would be)

* ``RunOptions`` is a frozen dataclass with one field per run flag:
  ``markdown_list``, ``validate_database``, ``deleted_list``,
  ``backlink_file_types``, ``dry_run``, ``change_only``, ``tag_case``,
  ``page_types``, ``mindmap_page_loc``, ``default_type``,
  ``ignore_type_check``.
* ``main.options_from(settings, **flags)`` builds one from resolved
  settings (``settings.load_settings``), then applies ``flags``.
* ``run`` raises ``DuplicateIdError`` (exit 2) and ``MissingTypeError``
  (exit 3) before changing anything.
* Called from Python, ``run`` never prompts. Untyped pages raise
  ``MissingTypeError`` unless you set ``default_type`` or
  ``ignore_type_check``, or pass ``ask=`` (a function that returns a type
  or None per page).

Generated reference
-------------------

``markdown_linker --help``, generated from the code on every docs build:

.. literalinclude:: _generated/help.txt
   :language: text
