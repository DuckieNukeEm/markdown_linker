Configuration
=============

Where a setting comes from
--------------------------

First match wins:

1. a command-line flag
2. ``.backlinks``, the nearest one found walking up from the current folder
3. the ``config`` table in the database
4. the built-in default

So ``.backlinks`` is for settings that belong to the wiki, the database is
for settings you set once and forget, and flags are for one-off runs.

Settings
--------

.. list-table::
   :header-rows: 1
   :widths: 30 15 55

   * - Key
     - Default
     - Meaning (and its flag)
   * - ``SQLITE_DB_PATH``
     - required
     - Database file. Only in ``.backlinks`` or ``--db``.
   * - ``ROOT_DIR``
     - its folder
     - Wiki root. ``--root``.
   * - ``BACKLINK_FILE_TYPES``
     - ``[.md]``
     - Files that may get a backlinks section. ``--types``.
   * - ``CHANGE_ONLY``
     - ``false``
     - Only pages modified since the last run. ``--change-only``.
   * - ``TAG_CASE``
     - ``keep``
     - ``keep``, ``lower``, ``upper`` or ``proper``. ``--tag-case``.
   * - ``PAGE_TYPES``
     - nine types
     - Allowed values of ``type:``. No flag.
   * - ``DEFAULT_TYPE``
     - none
     - Type given to untyped pages. ``--default-type``.
   * - ``IGNORE_TYPE_CHECK``
     - ``false``
     - Don't ask for or require a type. ``--ignore-type-check``.
   * - ``MINDMAP_PAGE_LOC``
     - none
     - Where to write the mind map page. ``--mindmap-page-loc``.

Relative paths in ``.backlinks`` resolve against the folder ``.backlinks`` is
in. ``MINDMAP_PAGE_LOC`` is the exception: it is relative to ``ROOT_DIR``.

Settings in the database
------------------------

.. code-block:: bash

   backlinks --config TAG_CASE=lower DEFAULT_TYPE=note
   backlinks --del-config DEFAULT_TYPE

Values are read as YAML, so ``true``, ``3`` and ``[.md, .html]`` do what you
expect. Neither command runs a pass. ``SQLITE_DB_PATH``, ``LAST_UPDATE`` and
``LAST_RUN`` can't be set this way. The tool writes the last two itself:
``LAST_RUN`` holds the inputs of the most recent run, which helps when you are
trying to work out what happened.

A bad value for a known setting (``TAG_CASE=shouty``, a ``DEFAULT_TYPE`` not in
``PAGE_TYPES``) stops the run with exit code 1 and names the key. A misspelled
*key* is not caught: it is stored and ignored. If a setting seems to have no
effect, check its spelling against the table above.

Full reference
--------------

This is ``backlinks --help``, generated from the code when these docs are
built:

.. literalinclude:: _generated/help.txt
   :language: text
