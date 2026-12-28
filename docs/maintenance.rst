Maintenance: report and move
============================

Two subcommands for looking after a wiki. Both find ``.markdown_linker`` and the
database the same way a normal run does. The code is in
``src/markdown_linker/report.py`` and ``src/markdown_linker/move.py``.

markdown_linker report
----------------------

List what needs fixing. It reads the database only and never changes it,
unless ``--refresh`` runs first.

.. code-block:: text

   $ markdown_linker report
   Broken links: 13
     /SlipBox/...md -> /SlipBox/missing.md
     ...
   Pages with no links in or out: 59
     ...
   Tags that differ only by case: 16
     accuracy: Accuracy, accuracy
     actions: Actions, actions
     ...
   Untyped pages: 183
     ...

For scripts and CI, ``--json`` prints the same lists keyed by check, and
``--fail-on`` turns chosen checks into a failing exit code:

.. code-block:: text

   $ markdown_linker report --json --fail-on broken
   {"broken": ["/SlipBox/...md -> /SlipBox/missing.md", ...], "orphans": [...], "case_tags": [...], "untyped": [...]}
   ERROR markdown_linker.main: report --fail-on: broken found something
   $ echo $?
   4

Every option:

.. code-block:: bash

   markdown_linker report --db .git/backlinks.db --json --fail-on broken,case-tags --refresh

.. list-table::
   :header-rows: 1
   :widths: 20 16 24 40

   * - Option
     - Type
     - Default
     - Meaning
   * - ``--db``
     - path
     - ``SQLITE_DB_PATH`` from ``.markdown_linker``
     - The database to read. If it doesn't exist, that's an error (exit 1,
       "run markdown_linker first"), and nothing is created.
   * - ``--json``
     - flag
     - off
     - Print one JSON object instead of the text:
       ``{"broken": [...], "orphans": [...], "case_tags": [...],
       "untyped": [...]}``. Each list holds the same strings as the text
       report.
   * - ``--fail-on``
     - one or more of ``broken``, ``orphans``, ``case-tags``, ``untyped``
       (space- or comma-separated; may repeat)
     - none
     - Exit 4 if any chosen check lists anything. The report still prints,
       and an ERROR line on stderr names the checks. An unknown name is a
       usage error (exit 2).
   * - ``--refresh``
     - flag
     - off
     - Run first: a normal ``markdown_linker`` run with your settings (and
       ``--db``), quiet. If that run fails, its exit code is returned and
       no report prints.
   * - ``-h``, ``--help``
     - flag
     -
     - Print the help, then exit.

The four checks:

Broken links
   Links that resolve to no file (every form in :doc:`concepts`). Shown
   as ``page -> link``, the link as written.
Pages with no links in or out
   Pages with no links of their own that no other page links to.
Tags that differ only by case
   Shown as ``lowercase: variant, variant``. Fix with ``TAG_CASE`` (see
   :doc:`configuration`).
Untyped pages
   Pages with no ``type:``. See :doc:`types`.

Exit codes: 0 (the report printed, even if it lists problems, without
``--fail-on``), 1 (no database path, or the database doesn't exist), 2 (a
bad ``--fail-on`` name), 4 (a ``--fail-on`` check found something). With
``--refresh``, a failed run's code (1, 2 or 3).

The generated mind map page is left out of all four. The results are only as
fresh as the last ``markdown_linker`` run. Python entry points:
``markdown_linker.report.report(db_path)`` returns ``[(key, title,
[items])]``; ``render()`` formats it as text, ``as_json()`` as JSON, and
``failing(sections, keys)`` lists the keys that found something.

markdown_linker move
--------------------

Move a page and rewrite every link to it in other pages.

.. code-block:: text

   $ markdown_linker move /Recipes/cacio_e_pepe.md /Recipes/Pasta/cacio_e_pepe.md
   moved /Recipes/cacio_e_pepe.md -> /Recipes/Pasta/cacio_e_pepe.md; rewrote 1 link(s) in 1 page(s)

Every option:

.. code-block:: text

   $ markdown_linker move /Recipes/cacio_e_pepe.md /Recipes/Pasta/cacio_e_pepe.md \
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
   * - ``-h``, ``--help``
     - flag
     -
     - Print the help, then exit.

What it does, in order:

1. It checks everything first: OLD exists, NEW doesn't, and NEW ends in
   ``.md``. An error (exit 1) changes nothing.
2. It scans every page under the root. It doesn't rely on the database,
   which may be stale. Every link that resolves to OLD (any form in
   :doc:`concepts`) is rewritten to NEW, in the form it was written:

   * ``/a.md`` stays absolute; ``a.md`` or ``../a.md`` stays relative to its
     page
   * no ``.md`` stays without; a Wiki.js ``/en`` prefix is kept
   * ``[[old]]`` gets the new file name; ``[[folder/old]]`` the new path;
     a path is also used when the new name alone would be ambiguous
   * ``[[Title]]`` links that matched a page title are left alone (a move
     doesn't change the title)
   * for ``[text][ref]`` links, the ``[ref]: target`` definition is
     rewritten
   * ``#anchor`` and ``?query`` are kept; a target with spaces becomes
     ``<...>``
   * links inside code are left alone
3. Locked pages, and pages whose front matter can't be read, are not
   written. A warning names each one, because it still links to the old
   path.
4. It moves the file.
5. It runs ``markdown_linker`` on the new page and every page that linked to it,
   with the old path marked as deleted. That's the same thing the git hook
   does for a rename. Backlinks sections and the database end up under the
   new path.

Exit codes: 0 (moved, or the dry run printed), 1 (a check in step 1
failed, or a settings error), 2 (bad arguments). The follow-up run in step 5
never prompts for types.

Python entry points: ``markdown_linker.move.plan_move(root, old, new)`` returns
``(rewrites, locked)`` and changes nothing. ``apply_move(root, old, new,
rewrites)`` writes the pages and moves the file.
