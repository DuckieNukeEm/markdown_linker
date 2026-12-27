Configuration
=============

All settings are read by ``src/backlinks/settings.py``. ``resolve(cli,
dotfile, db_config)`` merges the sources, checks the values, and returns one
dict that ``main.cli`` turns into a ``RunOptions``.

Where a setting comes from
--------------------------

First match wins:

1. a command-line flag
2. ``.backlinks``, the nearest one walking up from the current folder
3. the ``config`` table in the database (``backlinks --config KEY=VALUE``)
4. the built-in default

Rules worth knowing:

* Relative paths in ``.backlinks`` resolve against the folder ``.backlinks``
  is in. ``MINDMAP_PAGE_LOC`` is the exception: it's relative to
  ``ROOT_DIR``.
* ``.backlinks`` always supplies ``ROOT_DIR``. When the key is missing it is
  ``.backlinks``'s own folder. So whenever a ``.backlinks`` exists, a
  ``ROOT_DIR`` stored with ``--config`` is overridden. The tool warns you when
  you store a key that ``.backlinks`` already sets.
* ``--config`` checks a value the same way a run does, against the
  settings it will live with, and refuses a bad one (exit code 1, nothing
  stored). A misspelled *key* is still stored and ignored.

Settings
--------

Each setting below shows every place it can be set. All examples were run
against a test wiki.

SQLITE_DB_PATH
~~~~~~~~~~~~~~

======================  ======================================================
Type                    path
Default                 none, required
Flag                    ``--db PATH``
``--config``            no (reserved)
======================  ======================================================

The SQLite database file. It's created on first use, and a relative path is
resolved against the folder ``.backlinks`` is in.

.. code-block:: bash

   # .backlinks
   SQLITE_DB_PATH: .git/backlinks.db

   # flag
   backlinks --db /srv/wiki/.git/backlinks.db

``backlinks --config SQLITE_DB_PATH=x`` is refused with exit code 1, because
the database can't hold its own location. The old misspelling
``SQLLIGHT_DB_PATH`` is an error everywhere.

ROOT_DIR
~~~~~~~~

======================  ======================================================
Type                    path
Default                 the folder ``.backlinks`` is in
Flag                    ``--root PATH``
``--config``            yes, but only used when there's no ``.backlinks``
======================  ======================================================

The wiki root, which ``/`` means in a link.

.. code-block:: bash

   # .backlinks
   ROOT_DIR: wiki

   # config table (absolute path, used with --db and no .backlinks)
   backlinks --config ROOT_DIR=/srv/wiki

   # flag
   backlinks --root wiki

BACKLINK_FILE_TYPES
~~~~~~~~~~~~~~~~~~~

======================  ======================================================
Type                    list of file suffixes (one value is accepted too)
Default                 ``[.md]``
Flag                    ``--types EXT [EXT ...]``
``--config``            yes
======================  ======================================================

These file types may receive a ``# Backlinks`` section. The values are
lowercased. Including ``.html`` also makes the run read ``.html`` files.

.. code-block:: bash

   # .backlinks
   BACKLINK_FILE_TYPES: [.md, .html]

   # config table
   backlinks --config "BACKLINK_FILE_TYPES=[.md, .html]"

   # flag
   backlinks --types .md .html

CHANGE_ONLY
~~~~~~~~~~~

======================  ======================================================
Type                    bool
Default                 ``false``
Flag                    ``--change-only`` / ``--no-change-only``
``--config``            yes
======================  ======================================================

Only read pages modified since the last run (``LAST_UPDATE``). It's ignored
with ``--validate-database``. Any value other than ``true`` or ``false`` is an
error.

.. code-block:: bash

   # .backlinks
   CHANGE_ONLY: true

   # config table
   backlinks --config CHANGE_ONLY=true

   # flag
   backlinks --change-only

TAG_CASE
~~~~~~~~

======================  ======================================================
Type                    one of ``keep``, ``lower``, ``upper``, ``proper``
Default                 ``keep``
Flag                    ``--tag-case MODE``
``--config``            yes
======================  ======================================================

This recases tags, both in the database and in the front matter of the pages
a run reads. Locked pages keep their tags as written. The value is
case-insensitive.

.. code-block:: bash

   # .backlinks
   TAG_CASE: lower

   # config table
   backlinks --config TAG_CASE=lower

   # flag
   backlinks --tag-case lower

PAGE_TYPES
~~~~~~~~~~

======================  ======================================================
Type                    list of strings (one value is accepted too)
Default                 ``[note, quote, book, chapter, landing, recipe, idea, plan,
                        connection, howto]``
Flag                    none
``--config``            yes
======================  ======================================================

The allowed values of ``type:``. This list *replaces* the default list; it
doesn't add to it. Values are trimmed and lowercased. A page whose type isn't
in the list is stored with no type, and the run logs a warning. See
:doc:`types`.

.. code-block:: bash

   # .backlinks
   PAGE_TYPES: [note, essay]

   # config table
   backlinks --config "PAGE_TYPES=[note, essay]"

DEFAULT_TYPE
~~~~~~~~~~~~

======================  ======================================================
Type                    string, one of ``PAGE_TYPES``
Default                 none
Flag                    ``--default-type TYPE``
``--config``            yes
======================  ======================================================

This type is given, without asking, to every page the run reads that has no
``type:``. A value not in ``PAGE_TYPES`` is an error. Setting it to an empty
string turns it off.

.. code-block:: bash

   # .backlinks
   DEFAULT_TYPE: note

   # config table
   backlinks --config DEFAULT_TYPE=note

   # flag
   backlinks --default-type note

IGNORE_TYPE_CHECK
~~~~~~~~~~~~~~~~~

======================  ======================================================
Type                    bool
Default                 ``false``
Flag                    ``--ignore-type-check`` / ``--no-ignore-type-check``
``--config``            yes
======================  ======================================================

``true`` leaves untyped pages alone: no prompt, and no failure when there's
no terminal. If both are set, it wins over ``DEFAULT_TYPE``. On the command
line, the two flags can't be used together (exit code 2).

.. code-block:: bash

   # .backlinks
   IGNORE_TYPE_CHECK: true

   # config table
   backlinks --config IGNORE_TYPE_CHECK=true

   # flag
   backlinks --ignore-type-check

MINDMAP_PAGE_LOC
~~~~~~~~~~~~~~~~

======================  ======================================================
Type                    ``.md`` path, relative to ``ROOT_DIR``
Default                 none (no mind map page)
Flag                    ``--mindmap-page-loc PATH`` (or ``--MINDMAP_PAGE_LOC``)
``--config``            yes
======================  ======================================================

Where to write the generated mind map page. It's stored as a wiki path, for
example ``maps/mind-map.md`` becomes ``/maps/mind-map.md``, and ``..`` can't
climb above the root. Anything not ending in ``.md`` is an error, and an
empty value turns it off. See :doc:`mind_map`.

.. code-block:: bash

   # .backlinks
   MINDMAP_PAGE_LOC: maps/mind-map.md

   # config table
   backlinks --config MINDMAP_PAGE_LOC=maps/mind-map.md

   # flag
   backlinks --mindmap-page-loc maps/mind-map.md

Everything at once
------------------

A ``.backlinks`` with every key:

.. code-block:: yaml

   SQLITE_DB_PATH: wiki.db
   ROOT_DIR: w
   BACKLINK_FILE_TYPES: [.md]
   CHANGE_ONLY: false
   TAG_CASE: lower
   PAGE_TYPES: [note, quote, book, landing, recipe, idea, plan, connection, howto]
   DEFAULT_TYPE: note
   IGNORE_TYPE_CHECK: false
   MINDMAP_PAGE_LOC: Mind_Map.md

Every key ``--config`` accepts, stored in one call. Values are parsed as
YAML. Each key is logged, with a warning for keys that ``.backlinks``
already sets:

.. code-block:: text

   $ backlinks --config "BACKLINK_FILE_TYPES=[.md]" CHANGE_ONLY=false TAG_CASE=lower \
         "PAGE_TYPES=[note, quote, book, landing, recipe, idea, plan, connection, howto]" \
         DEFAULT_TYPE=note IGNORE_TYPE_CHECK=false MINDMAP_PAGE_LOC=Mind_Map.md
   INFO backlinks.settings: stored BACKLINK_FILE_TYPES = ['.md']
   ...
   INFO backlinks.settings: stored MINDMAP_PAGE_LOC = 'Mind_Map.md'

   $ backlinks --del-config TAG_CASE DEFAULT_TYPE
   INFO backlinks.settings: deleted TAG_CASE
   INFO backlinks.settings: deleted DEFAULT_TYPE

Every run flag in one call. With ``--dry-run`` nothing is written:

.. code-block:: text

   $ backlinks /a.md /b.md --root w --db wiki.db --validate-database \
         --deleted /old.md --types .md --change-only --tag-case lower \
         --mindmap-page-loc Mind_Map.md --default-type note --dry-run -q
   DRY RUN: no pages written, no database changes kept.

   Pages: none

   Tables: none

Command-line options
--------------------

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
     - The pages to read, measured from ``ROOT_DIR``: ``/notes/a.md``, not
       relative to the current folder.
   * - ``--root``
     - path
     - see ``ROOT_DIR``
     - Wiki root.
   * - ``--db``
     - path
     - see ``SQLITE_DB_PATH``
     - Database file.
   * - ``--validate-database``
     - flag
     - off
     - Read every page and forget pages no longer on disk.
   * - ``--deleted``
     - one or more wiki paths
     - none
     - Pages deleted or moved away (old paths). Their links and backlinks
       are removed.
   * - ``--types``
     - one or more suffixes
     - ``.md``
     - ``BACKLINK_FILE_TYPES``.
   * - ``--change-only``, ``--no-change-only``
     - flag
     - not given
     - ``CHANGE_ONLY`` on / off for this run, over ``.backlinks`` and the
       database.
   * - ``--tag-case``
     - ``keep`` / ``lower`` / ``upper`` / ``proper``
     - ``keep``
     - ``TAG_CASE``.
   * - ``--mindmap-page-loc``
     - ``.md`` path
     - none
     - ``MINDMAP_PAGE_LOC``.
   * - ``--default-type``
     - string
     - none
     - ``DEFAULT_TYPE``. Not with ``--ignore-type-check``.
   * - ``--ignore-type-check``, ``--no-ignore-type-check``
     - flag
     - not given
     - ``IGNORE_TYPE_CHECK`` on / off for this run. Not with
       ``--default-type``.
   * - ``--dry-run``
     - flag
     - off
     - Write nothing; print what would change. See :doc:`dry_run`.
   * - ``--wikijs-snippet``
     - flag
     - off
     - Print the mind map viewer for Wiki.js, then exit. Needs no database.
   * - ``--config``
     - one or more ``KEY=VALUE``
     - none
     - Store settings in the database (values parsed as YAML), then exit.
   * - ``--del-config``
     - one or more keys
     - none
     - Delete settings from the database, then exit.
   * - ``-q``, ``--quiet``
     - flag
     - off
     - Only print warnings and errors. Reports and errors still print.

Reserved keys: ``--config`` refuses ``SQLITE_DB_PATH``, ``LAST_UPDATE``
(when the last run finished) and ``LAST_RUN`` (that run's settings, as JSON).
The tool writes the last two itself.

Exit codes: 0 ok, 1 settings error or unstaged edits in the hook, 2
duplicate page ids or bad arguments, 3 pages without a type and no terminal
(see :doc:`types`).

Generated reference
-------------------

``backlinks --help``, generated from the code on every docs build:

.. literalinclude:: _generated/help.txt
   :language: text
