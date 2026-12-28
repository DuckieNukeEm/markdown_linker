Configuration
=============

All settings are read by ``src/markdown_linker/settings.py``. ``resolve(cli,
dotfile, db_config)`` merges the sources, checks the values, and returns one
dict that ``main.cli`` turns into a ``RunOptions``.

Where a setting comes from
--------------------------

First match wins:

1. a command-line flag
2. ``.markdown_linker``, the nearest one walking up from the current folder
3. the ``config`` table in the database (``markdown_linker --config KEY=VALUE``)
4. the built-in default

Rules worth knowing:

* Relative paths in ``.markdown_linker`` resolve against the folder ``.markdown_linker``
  is in. ``MINDMAP_PAGE_LOC`` is the exception: it's relative to
  ``ROOT_DIR``.
* ``.markdown_linker`` always supplies ``ROOT_DIR``. When the key is missing it is
  ``.markdown_linker``'s own folder. So whenever a ``.markdown_linker`` exists, a
  ``ROOT_DIR`` stored with ``--config`` is overridden. The tool warns you when
  you store a key that ``.markdown_linker`` already sets.
* ``--config`` checks a value the same way a run does, against the
  settings it will live with, and refuses a bad one (exit code 1, nothing
  stored). A misspelled *key* is still stored and ignored.

Settings
--------

Each setting below shows every place it can be set. All examples were run
against a test wiki.

.. _cfg-db:

SQLITE_DB_PATH
~~~~~~~~~~~~~~

======================  ======================================================
Type                    path
Default                 none, required
Flag                    ``--db PATH``
``--config``            no (reserved)
======================  ======================================================

The SQLite database file. It's created on first use, and a relative path is
resolved against the folder ``.markdown_linker`` is in.

.. code-block:: bash

   # .markdown_linker
   SQLITE_DB_PATH: .git/backlinks.db

   # flag
   markdown_linker --db /srv/wiki/.git/backlinks.db

``markdown_linker --config SQLITE_DB_PATH=x`` is refused with exit code 1, because
the database can't hold its own location. The old misspelling
``SQLLIGHT_DB_PATH`` is an error everywhere.

.. _cfg-root-dir:

ROOT_DIR
~~~~~~~~

======================  ======================================================
Type                    path
Default                 the folder ``.markdown_linker`` is in
Flag                    ``--root PATH``
``--config``            yes, but only used when there's no ``.markdown_linker``
======================  ======================================================

The wiki root, which ``/`` means in a link.

.. code-block:: bash

   # .markdown_linker
   ROOT_DIR: wiki

   # config table (absolute path, used with --db and no .markdown_linker)
   markdown_linker --config ROOT_DIR=/srv/wiki

   # flag
   markdown_linker --root wiki

.. _cfg-types:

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

   # .markdown_linker
   BACKLINK_FILE_TYPES: [.md, .html]

   # config table
   markdown_linker --config "BACKLINK_FILE_TYPES=[.md, .html]"

   # flag
   markdown_linker --types .md .html

.. _cfg-change-only:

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

   # .markdown_linker
   CHANGE_ONLY: true

   # config table
   markdown_linker --config CHANGE_ONLY=true

   # flag
   markdown_linker --change-only

.. _cfg-tag-case:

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

   # .markdown_linker
   TAG_CASE: lower

   # config table
   markdown_linker --config TAG_CASE=lower

   # flag
   markdown_linker --tag-case lower

.. _cfg-page-types:

PAGE_TYPES
~~~~~~~~~~

======================  ======================================================
Type                    list of strings (one value is accepted too)
Default                 the list below
Flag                    none
``--config``            yes
======================  ======================================================

The allowed values of ``type:``. The default list, generated from the
code:

.. include:: _generated/default_types.txt

Setting this *replaces* the default list; it
doesn't add to it. Values are trimmed and lowercased. A page whose type isn't
in the list is stored with no type, and the run logs a warning. See
:doc:`types`.

.. code-block:: bash

   # .markdown_linker
   PAGE_TYPES: [note, essay]

   # config table
   markdown_linker --config "PAGE_TYPES=[note, essay]"

.. _cfg-default-type:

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

   # .markdown_linker
   DEFAULT_TYPE: note

   # config table
   markdown_linker --config DEFAULT_TYPE=note

   # flag
   markdown_linker --default-type note

.. _cfg-ignore-type-check:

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

   # .markdown_linker
   IGNORE_TYPE_CHECK: true

   # config table
   markdown_linker --config IGNORE_TYPE_CHECK=true

   # flag
   markdown_linker --ignore-type-check

.. _cfg-mindmap:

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

   # .markdown_linker
   MINDMAP_PAGE_LOC: maps/mind-map.md

   # config table
   markdown_linker --config MINDMAP_PAGE_LOC=maps/mind-map.md

   # flag
   markdown_linker --mindmap-page-loc maps/mind-map.md

Everything at once
------------------

A ``.markdown_linker`` with every key:

.. code-block:: yaml

   SQLITE_DB_PATH: wiki.db
   ROOT_DIR: w
   BACKLINK_FILE_TYPES: [.md]
   CHANGE_ONLY: false
   TAG_CASE: lower
   PAGE_TYPES: [note, quote, book, landing, recipe, idea, plan, connection, howto, chapter]
   DEFAULT_TYPE: note
   IGNORE_TYPE_CHECK: false
   MINDMAP_PAGE_LOC: Mind_Map.md

Every key ``--config`` accepts, stored in one call. Values are parsed as
YAML. Each key is logged, with a warning for keys that ``.markdown_linker``
already sets:

.. code-block:: text

   $ markdown_linker --config "BACKLINK_FILE_TYPES=[.md]" CHANGE_ONLY=false TAG_CASE=lower \
         "PAGE_TYPES=[note, quote, book, landing, recipe, idea, plan, connection, howto, chapter]" \
         DEFAULT_TYPE=note IGNORE_TYPE_CHECK=false MINDMAP_PAGE_LOC=Mind_Map.md
   INFO markdown_linker.settings: stored BACKLINK_FILE_TYPES = ['.md']
   ...
   INFO markdown_linker.settings: stored MINDMAP_PAGE_LOC = 'Mind_Map.md'

   $ markdown_linker --del-config TAG_CASE DEFAULT_TYPE
   INFO markdown_linker.settings: deleted TAG_CASE
   INFO markdown_linker.settings: deleted DEFAULT_TYPE

Every run flag, with its type and default, is in :doc:`running`. Exit
codes are listed there too.

Reserved keys
-------------

``--config`` refuses these (exit code 1, nothing stored):

==================  =========================================================
Key                 Why
==================  =========================================================
``SQLITE_DB_PATH``  The database can't hold its own location. Set it in
                    ``.markdown_linker`` or pass ``--db``.
``LAST_UPDATE``     Written by every run: when it finished. ``--change-only``
                    compares page times against it.
``LAST_RUN``        Written by every run: its ``RunOptions`` as JSON.
==================  =========================================================

.. code-block:: text

   $ markdown_linker --config SQLITE_DB_PATH=x
   ERROR markdown_linker.main: reserved key(s) ['SQLITE_DB_PATH']: set SQLITE_DB_PATH in .markdown_linker; LAST_UPDATE and LAST_RUN are written by markdown_linker

Python
------

.. code-block:: python

   from pathlib import Path
   from markdown_linker.settings import load_settings, locate

   dotfile, db_path = locate(None, Path.cwd())     # (--db flag, start folder)
   settings = load_settings({}, dotfile, db_path)  # {KEY: value}, validated

``load_settings(cli, dotfile, db_path)`` reads the ``config`` table
read-only and merges the three layers with ``resolve``. ``edit_config``
handles ``--config``/``--del-config``. All of them raise ``SettingsError``
(exit 1) with a message naming the bad key.
