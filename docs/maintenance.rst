Maintenance: report and move
============================

Two subcommands for looking after a wiki. Both find ``.backlinks`` and the
database the same way a normal run does. The code is in
``src/backlinks/report.py`` and ``src/backlinks/move.py``.

backlinks report
----------------

List what needs fixing. It reads the database only and never changes it.

.. code-block:: text

   $ backlinks report
   Broken links: 29
     /SlipBox/...md -> /SlipBox/missing.md
     ...
   Pages with no links in or out: 62
     ...
   Tags that differ only by case: 16
     accuracy: Accuracy, accuracy
     actions: Actions, actions
     ...
   Untyped pages: 183
     ...

Every option:

.. code-block:: bash

   backlinks report --db .git/backlinks.db

.. list-table::
   :header-rows: 1
   :widths: 20 16 24 40

   * - Option
     - Type
     - Default
     - Meaning
   * - ``--db``
     - path
     - ``SQLITE_DB_PATH`` from ``.backlinks``
     - The database to read. If it doesn't exist, that's an error (exit 1,
       "run backlinks first"), and nothing is created.

The four checks:

Broken links
   Links from a page to a wiki path that has no file. Shown as
   ``page -> link``.
Pages with no links in or out
   Pages with no links of their own that no other page links to.
Tags that differ only by case
   Shown as ``lowercase: variant, variant``. Fix with ``TAG_CASE`` (see
   :doc:`configuration`).
Untyped pages
   Pages with no ``type:``. See :doc:`types`.

The generated mind map page is left out of all four. The results are only as
fresh as the last ``backlinks`` run. Python entry points:
``backlinks.report.report(db_path)`` returns ``[(title, [items])]``, and
``render()`` formats it.

backlinks move
--------------

Move a page and rewrite every link to it in other pages.

.. code-block:: text

   $ backlinks move /Recipes/cacio_e_pepe.md /Recipes/Pasta/cacio_e_pepe.md
   moved /Recipes/cacio_e_pepe.md -> /Recipes/Pasta/cacio_e_pepe.md; rewrote 1 link(s) in 1 page(s)

Every option:

.. code-block:: text

   $ backlinks move /Recipes/cacio_e_pepe.md /Recipes/Pasta/cacio_e_pepe.md \
         --root Wiki --db Wiki/backlinks.db --dry-run -q
   would move /Recipes/cacio_e_pepe.md -> /Recipes/Pasta/cacio_e_pepe.md; would rewrite 1 link(s) in 1 page(s)
     /Recipes/RecipesLandingPage.md: 1 link(s)

.. list-table::
   :header-rows: 1
   :widths: 20 16 24 40

   * - Option
     - Type
     - Default
     - Meaning
   * - ``OLD``
     - path (required)
     -
     - The page to move. Either a wiki path (``/a.md``) or a file path that
       exists under the wiki root.
   * - ``NEW``
     - ``.md`` path (required)
     -
     - Where to move it. Must not exist yet. Missing folders are created.
   * - ``--root``
     - path
     - ``ROOT_DIR``
     - The wiki root.
   * - ``--db``
     - path
     - ``SQLITE_DB_PATH``
     - The database to update afterwards.
   * - ``--dry-run``
     - flag
     - off
     - List the pages and link counts that would change. Change nothing.
   * - ``-q``, ``--quiet``
     - flag
     - off
     - Only print warnings and errors (the result line still prints).

What it does, in order:

1. It checks everything first: OLD exists, NEW doesn't, and NEW ends in
   ``.md``. An error (exit 1) changes nothing.
2. It scans every page under the root. It doesn't rely on the database,
   which may be stale. Every link to OLD is rewritten to NEW:
   * ``#anchor`` and ``?query`` are kept
   * a target with spaces becomes ``<...>``
   * links inside code are left alone
3. Locked pages, and pages whose front matter can't be read, are not
   written. A warning names each one, because it still links to the old
   path.
4. It moves the file.
5. It runs ``backlinks`` on the new page and every page that linked to it,
   with the old path marked as deleted. That's the same thing the git hook
   does for a rename. Backlinks sections and the database end up under the
   new path.

Python entry points: ``backlinks.move.plan_move(root, old, new)`` returns
``(rewrites, locked)`` and changes nothing. ``apply_move(root, old, new,
rewrites)`` writes the pages and moves the file.
