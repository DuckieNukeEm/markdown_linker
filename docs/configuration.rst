Configuration
=============

All settings are read by ``src/markdown_linker/settings.py``. ``resolve(cli,
dotfile, db_config)`` merges the sources, checks the keys and values, and
returns one dict that ``main.cli`` turns into a ``RunOptions``.

Where a setting comes from
--------------------------

First match wins:

1. a command-line flag
2. ``.markdown_linker``, the nearest one walking up from the current folder
   (``markdown_linker config set KEY=VALUE``)
3. the ``config`` table in the database
   (``markdown_linker config set --in-db KEY=VALUE``)
4. the built-in default

``markdown_linker config show`` prints every setting and which of the four it
came from.

Rules worth knowing:

* Relative paths in ``.markdown_linker`` resolve against the folder
  ``.markdown_linker`` is in. ``MINDMAP_PAGE_LOC`` is the exception: it's
  relative to ``ROOT_DIR``.
* ``.markdown_linker`` always supplies ``ROOT_DIR``. When the key is missing
  it is ``.markdown_linker``'s own folder. So whenever a ``.markdown_linker``
  exists, a ``ROOT_DIR`` stored in the database is overridden. The tool warns
  you when you store a database key that ``.markdown_linker`` already sets.
* ``config set`` checks a value the same way a run does, against the
  settings it will live with, and refuses a bad one (exit code 1, nothing
  written).
* An unknown key is an error, in ``.markdown_linker``, in the database, and
  in ``config set``. The message names the closest valid key.

The config commands
-------------------

.. list-table::
   :header-rows: 1
   :widths: 46 54

   * - Command
     - What it does
   * - ``markdown_linker config set KEY=VALUE ... [--db PATH]``
     - Write keys to the nearest ``.markdown_linker``. With no
       ``.markdown_linker``, one is created in the current folder; it then
       needs ``SQLITE_DB_PATH`` in the same call. Values are parsed as YAML.
       Comments in the file are not kept (a warning says so).
   * - ``markdown_linker config set --in-db KEY=VALUE ... [--db PATH]``
     - Write keys to the database's ``config`` table instead.
   * - ``markdown_linker config unset KEY ... [--in-db] [--db PATH]``
     - Remove keys from ``.markdown_linker`` (or, with ``--in-db``, the
       table). A key that's set nowhere is logged as ``not set:``. An unknown
       key that is stored can be removed, so a bad file or table can be
       fixed.
   * - ``markdown_linker config get KEY [--db PATH]``
     - Print the value a run would use, as JSON.
   * - ``markdown_linker config show [--db PATH]``
     - Print every setting as ``KEY = value  (from source)``. The source is
       ``flag`` (only ``--db``), ``.markdown_linker``, ``database`` or
       ``default``.
   * - ``-h``, ``--help`` (after any of the above, or ``config -h``)
     - Print that command's help, then exit.

None of them runs a pass. ``--db PATH`` picks the database, as in a run.

.. code-block:: text

   $ markdown_linker config set SQLITE_DB_PATH=wiki.db ROOT_DIR=w TAG_CASE=lower
   INFO markdown_linker.settings: stored SQLITE_DB_PATH = 'wiki.db' in /srv/.markdown_linker
   INFO markdown_linker.settings: stored ROOT_DIR = 'w' in /srv/.markdown_linker
   INFO markdown_linker.settings: stored TAG_CASE = 'lower' in /srv/.markdown_linker

   $ markdown_linker config set --in-db TAG_CASE=upper
   INFO markdown_linker.settings: stored TAG_CASE = 'upper'

   $ markdown_linker config get TAG_CASE
   "lower"

   $ markdown_linker config set TAG_CASE=shouty
   ERROR markdown_linker.main: TAG_CASE must be one of keep, lower, upper, proper

   $ markdown_linker config set PAGE_TYPE=note
   ERROR markdown_linker.main: config set: unknown key 'PAGE_TYPE'; did you mean PAGE_TYPES? Valid keys: BACKLINK_FILE_TYPES, CHANGE_ONLY, DEFAULT_TYPE, EXTRA_PAGE_TYPES, MINDMAP_PAGE_LOC, PAGE_TYPES, ROOT_DIR, SQLITE_DB_PATH, TAG_CASE, TEMPLATES_DIR, TYPE_CHECK

   $ markdown_linker config unset TAG_CASE
   INFO markdown_linker.settings: deleted TAG_CASE

``config show`` on a ``.markdown_linker`` with every key except
``DEFAULT_TYPE`` and ``TAG_CASE``, with ``TAG_CASE`` stored in the database:

.. code-block:: text

   $ markdown_linker config show
   SQLITE_DB_PATH = "/srv/wiki.db"  (from .markdown_linker)
   ROOT_DIR = "/srv/w"  (from .markdown_linker)
   BACKLINK_FILE_TYPES = [".md"]  (from .markdown_linker)
   CHANGE_ONLY = false  (from .markdown_linker)
   TAG_CASE = "upper"  (from database)
   PAGE_TYPES = ["note", "quote", "book", "essay"]  (from .markdown_linker)
   MINDMAP_PAGE_LOC = "/Mind_Map.md"  (from .markdown_linker)
   DEFAULT_TYPE = null  (from default)
   EXTRA_PAGE_TYPES = ["essay"]  (from .markdown_linker)
   TYPE_CHECK = false  (from .markdown_linker)
   TEMPLATES_DIR = "/srv/templates"  (from .markdown_linker)

``PAGE_TYPES`` is shown with ``EXTRA_PAGE_TYPES`` added, as a run uses it.

Settings
--------

Each setting below shows every place it can be set.

.. _cfg-db:

SQLITE_DB_PATH
~~~~~~~~~~~~~~

======================  ======================================================
Type                    path
Default                 none, required
Flag                    ``--db PATH``
Database                no (reserved)
======================  ======================================================

The SQLite database file. It's created on first use, and a relative path is
resolved against the folder ``.markdown_linker`` is in.

.. code-block:: bash

   # .markdown_linker
   SQLITE_DB_PATH: .git/backlinks.db

   # same, written by the tool
   markdown_linker config set SQLITE_DB_PATH=.git/backlinks.db

   # flag
   markdown_linker --db /srv/wiki/.git/backlinks.db

``config set --in-db SQLITE_DB_PATH=x`` is refused with exit code 1, because
the database can't hold its own location. ``config unset SQLITE_DB_PATH`` is
refused too: ``.markdown_linker`` needs it. The old misspelling
``SQLLIGHT_DB_PATH`` is an error everywhere.

.. _cfg-root-dir:

ROOT_DIR
~~~~~~~~

======================  ======================================================
Type                    path
Default                 the folder ``.markdown_linker`` is in
Flag                    ``--root PATH``
Database                yes, but only used when there's no ``.markdown_linker``
======================  ======================================================

The wiki root, which ``/`` means in a link.

.. code-block:: bash

   # .markdown_linker
   ROOT_DIR: wiki

   # database (absolute path, used with --db and no .markdown_linker)
   markdown_linker config set --in-db --db wiki.db ROOT_DIR=/srv/wiki

   # flag
   markdown_linker --root wiki

.. _cfg-types:

BACKLINK_FILE_TYPES
~~~~~~~~~~~~~~~~~~~

======================  ======================================================
Type                    list of file suffixes (one value is accepted too)
Default                 ``[.md]``
Flag                    ``--types EXT [EXT ...]``
Database                yes
======================  ======================================================

These file types may receive a ``# Backlinks`` section. The values are
lowercased. Including ``.html`` also makes the run read ``.html`` files.

.. code-block:: bash

   # .markdown_linker
   BACKLINK_FILE_TYPES: [.md, .html]

   # database
   markdown_linker config set --in-db "BACKLINK_FILE_TYPES=[.md, .html]"

   # flag
   markdown_linker --types .md .html

.. _cfg-change-only:

CHANGE_ONLY
~~~~~~~~~~~

======================  ======================================================
Type                    bool
Default                 ``false``
Flag                    ``--change-only`` / ``--no-change-only``
Database                yes
======================  ======================================================

Only read pages modified since the last run (``LAST_UPDATE``). It's ignored
with ``--validate-database`` and by the git hook. Any value other than
``true`` or ``false`` is an error.

.. code-block:: bash

   # .markdown_linker
   CHANGE_ONLY: true

   # database
   markdown_linker config set --in-db CHANGE_ONLY=true

   # flag
   markdown_linker --change-only

.. _cfg-tag-case:

TAG_CASE
~~~~~~~~

======================  ======================================================
Type                    one of ``keep``, ``lower``, ``upper``, ``proper``
Default                 ``keep``
Flag                    ``--tag-case MODE``
Database                yes
======================  ======================================================

This recases tags, both in the database and in the front matter of the pages
a run reads. Locked pages keep their tags as written. The value is
case-insensitive.

.. code-block:: bash

   # .markdown_linker
   TAG_CASE: lower

   # database
   markdown_linker config set --in-db TAG_CASE=lower

   # flag
   markdown_linker --tag-case lower

.. _cfg-page-types:

PAGE_TYPES
~~~~~~~~~~

======================  ======================================================
Type                    list of strings (one value is accepted too)
Default                 the list below
Flag                    none
Database                yes
======================  ======================================================

The allowed values of ``type:``. The default list, generated from the
code:

.. include:: _generated/default_types.txt

Setting this *replaces* the default list; to add to it, use
``EXTRA_PAGE_TYPES``. Values are trimmed and lowercased. A page whose type
isn't in the list is stored with no type, and the run logs a warning. See
:doc:`types`.

.. code-block:: bash

   # .markdown_linker
   PAGE_TYPES: [note, essay]

   # database
   markdown_linker config set --in-db "PAGE_TYPES=[note, essay]"

.. _cfg-extra-page-types:

EXTRA_PAGE_TYPES
~~~~~~~~~~~~~~~~

======================  ======================================================
Type                    list of strings (one value is accepted too)
Default                 ``[]``
Flag                    none
Database                yes
======================  ======================================================

Types added to the end of ``PAGE_TYPES``, so you keep the defaults. Values
are trimmed and lowercased, and a type already in ``PAGE_TYPES`` is not
added twice. A mapping or a number is an error.

.. code-block:: bash

   # .markdown_linker
   EXTRA_PAGE_TYPES: [essay, poem]

   # database
   markdown_linker config set --in-db "EXTRA_PAGE_TYPES=[essay, poem]"

.. _cfg-default-type:

DEFAULT_TYPE
~~~~~~~~~~~~

======================  ======================================================
Type                    string, one of ``PAGE_TYPES`` (with the extras)
Default                 none
Flag                    ``--default-type TYPE``
Database                yes
======================  ======================================================

This type is given, without asking, to every page the run reads that has no
``type:``, whatever ``TYPE_CHECK`` says. A value not in ``PAGE_TYPES`` is an
error. Setting it to an empty string turns it off.

.. code-block:: bash

   # .markdown_linker
   DEFAULT_TYPE: note

   # database
   markdown_linker config set --in-db DEFAULT_TYPE=note

   # flag
   markdown_linker --default-type note

.. _cfg-type-check:

TYPE_CHECK
~~~~~~~~~~

======================  ======================================================
Type                    bool
Default                 ``false``
Flag                    ``--type-check`` / ``--no-type-check``
Database                yes
======================  ======================================================

``true`` makes every untyped page get a type before anything is written:
you're asked in a terminal, and with no terminal the run stops with exit
code 3. ``DEFAULT_TYPE``, when set, is used instead of asking. ``false``
(the default) leaves untyped pages alone. See :doc:`types`.

This replaced ``IGNORE_TYPE_CHECK``, which is now an error naming
``TYPE_CHECK``. ``IGNORE_TYPE_CHECK: true`` is the same as the new default,
so just remove it.

.. code-block:: bash

   # .markdown_linker
   TYPE_CHECK: true

   # database
   markdown_linker config set --in-db TYPE_CHECK=true

   # flag
   markdown_linker --type-check

.. _cfg-mindmap:

MINDMAP_PAGE_LOC
~~~~~~~~~~~~~~~~

======================  ======================================================
Type                    ``.md`` path, relative to ``ROOT_DIR``
Default                 none (no mind map page)
Flag                    ``--mindmap-page-loc PATH``
Database                yes
======================  ======================================================

Where to write the generated mind map page. It's stored as a wiki path, for
example ``maps/mind-map.md`` becomes ``/maps/mind-map.md``, and ``..`` can't
climb above the root. Anything not ending in ``.md`` is an error, and an
empty value turns it off. See :doc:`mind_map`.

.. code-block:: bash

   # .markdown_linker
   MINDMAP_PAGE_LOC: maps/mind-map.md

   # database
   markdown_linker config set --in-db MINDMAP_PAGE_LOC=maps/mind-map.md

   # flag
   markdown_linker --mindmap-page-loc maps/mind-map.md

.. _cfg-templates-dir:

TEMPLATES_DIR
~~~~~~~~~~~~~

======================  ======================================================
Type                    folder path
Default                 none (only the packaged templates)
Flag                    none
Database                yes (relative to the current folder there)
======================  ======================================================

Your own body templates for ``mdpage new``: ``<type>.md`` for one type,
``default.md`` for the rest. In ``.markdown_linker`` it's relative to the
file's folder. ``mdpage new`` stops with an error if it's set and isn't a
folder; a run never reads it. Templates and placeholders: :doc:`mdpage`.

.. code-block:: bash

   # .markdown_linker
   TEMPLATES_DIR: templates

   # same, written by the tool
   markdown_linker config set TEMPLATES_DIR=templates

Everything at once
------------------

Every key, written to a new ``.markdown_linker`` in one call. Values are
parsed as YAML, and each key is logged:

.. code-block:: text

   $ markdown_linker config set SQLITE_DB_PATH=wiki.db ROOT_DIR=w "BACKLINK_FILE_TYPES=[.md]" \
         CHANGE_ONLY=false TAG_CASE=lower "PAGE_TYPES=[note, quote, book]" \
         "EXTRA_PAGE_TYPES=[essay]" DEFAULT_TYPE=note TYPE_CHECK=false \
         MINDMAP_PAGE_LOC=Mind_Map.md TEMPLATES_DIR=templates
   INFO markdown_linker.settings: stored SQLITE_DB_PATH = 'wiki.db' in /srv/.markdown_linker
   ...
   INFO markdown_linker.settings: stored TEMPLATES_DIR = 'templates' in /srv/.markdown_linker

The file it writes:

.. code-block:: yaml

   SQLITE_DB_PATH: wiki.db
   ROOT_DIR: w
   BACKLINK_FILE_TYPES:
   - .md
   CHANGE_ONLY: false
   TAG_CASE: lower
   PAGE_TYPES:
   - note
   - quote
   - book
   EXTRA_PAGE_TYPES:
   - essay
   DEFAULT_TYPE: note
   TYPE_CHECK: false
   MINDMAP_PAGE_LOC: Mind_Map.md
   TEMPLATES_DIR: templates

Every run flag, with its type and default, is in :doc:`running`. Exit
codes are listed there too.

Errors
------

An unknown key, in ``.markdown_linker`` or the database, stops every
command that reads settings (exit code 1):

.. code-block:: text

   $ markdown_linker -q
   ERROR markdown_linker.main: database config table: unknown key 'SOM_VAR'. Valid keys: BACKLINK_FILE_TYPES, CHANGE_ONLY, DEFAULT_TYPE, EXTRA_PAGE_TYPES, MINDMAP_PAGE_LOC, PAGE_TYPES, ROOT_DIR, TAG_CASE, TEMPLATES_DIR, TYPE_CHECK; remove it: markdown_linker config unset --in-db SOM_VAR

   $ markdown_linker -q        # .markdown_linker still has IGNORE_TYPE_CHECK
   ERROR markdown_linker.main: .markdown_linker: IGNORE_TYPE_CHECK was replaced by TYPE_CHECK (default false; TYPE_CHECK: true asks for or requires a type)

Reserved keys
-------------

``config set --in-db`` and ``config unset --in-db`` refuse these (exit code
1, nothing stored). A run ignores ``LAST_UPDATE`` and ``LAST_RUN`` when it
reads the table.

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

   $ markdown_linker config set --in-db SQLITE_DB_PATH=x
   ERROR markdown_linker.main: reserved key(s) ['SQLITE_DB_PATH']: set SQLITE_DB_PATH in .markdown_linker; LAST_UPDATE and LAST_RUN are written by markdown_linker

Python
------

.. code-block:: python

   from pathlib import Path
   from markdown_linker.settings import load_settings, locate

   dotfile, db_path = locate(None, Path.cwd())     # (--db flag, start folder)
   settings = load_settings({}, dotfile, db_path)  # {KEY: value}, validated

``load_settings(cli, dotfile, db_path)`` reads the ``config`` table
read-only and merges the three layers with ``resolve``. ``edit_dotfile``
backs ``config set`` / ``config unset``, ``edit_config`` their ``--in-db``
form, and ``sources`` backs ``config show``. All of them raise
``SettingsError`` (exit 1) with a message naming the bad key.
