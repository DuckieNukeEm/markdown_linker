Dry runs
========

``--dry-run`` does a whole run against an in-memory copy of the database,
prints what *would* change, and throws the copy away. No page is written.
The database file isn't touched, and isn't created if it doesn't exist. The
report code is ``src/markdown_linker/pipeline/dry_run.py``.

Example
-------

The example wiki (see :doc:`running`) before its first run, reading only
``/beta.md``. Alpha links to Beta, so Alpha is read too (ids shortened):

.. code-block:: text

   $ markdown_linker /beta.md --dry-run --type-check
   INFO markdown_linker.book.book: would update /beta.md
   INFO markdown_linker.book.book: would update /alpha.md
   INFO markdown_linker.main: would update 2 page(s): +1 backlinks, -0 removed, 0 re-typed, 0 skipped
   DRY RUN: no pages written, no database changes kept.

   Pages: 2 would change
     /beta.md
       ~ front matter  adds backlink, date, id, lock
     /alpha.md
       + backlink  [Beta](/beta.md)
       ~ front matter  adds backlink, date, id, lock

   Pages without a type: 1 (a real run would ask, or fail without a terminal)
     /beta.md

   Tables: 7 rows would change
     md_tracker
       insert  unique_id=919b...  file_path=/alpha.md  title=Alpha  tags=intro, books  type=note  edit_date=2026-12-28T18:29:03.690Z  links_nbr=0  backlinks_nbr=1
       insert  unique_id=ebfb...  file_path=/beta.md  title=Beta  tags=intro  type=None  edit_date=2026-12-28T18:29:03.690Z  links_nbr=1  backlinks_nbr=0
     linkage
       insert  source_id=919b...  source_to_target_link=/beta.md  is_backlink=1  target_id=ebfb...  status=Valid  can_backlink=0  context=None
       insert  source_id=ebfb...  source_to_target_link=/alpha.md  is_backlink=0  target_id=None  status=Valid  can_backlink=1  context=Short sentences. Back to alpha.
     page_tag
       insert  page_id=919b...  tag=books
       insert  page_id=919b...  tag=intro
       insert  page_id=ebfb...  tag=intro

The log lines go to stderr; the report goes to stdout, so
``markdown_linker --dry-run > plan.txt`` saves just the report.

Every option
------------

``--dry-run`` combines with every run flag; the report shows what that run
would do. ``-q`` hides the log lines but not the report:

.. code-block:: text

   $ markdown_linker /Food/Cookies.md --root wiki --db wiki.db \
         --deleted /Cars/chevy.md --types .md --no-change-only \
         --tag-case lower --default-type note --dry-run -q
   DRY RUN: no pages written, no database changes kept.
   ...

Each flag is described in :doc:`running`.

.. list-table::
   :header-rows: 1
   :widths: 22 14 14 50

   * - Option
     - Type
     - Default
     - Meaning
   * - ``--dry-run``
     - flag
     - off
     - Run, report, keep nothing.
   * - ``-q``, ``--quiet``
     - flag
     - off
     - Hide the INFO log lines. The report still prints.

``--dry-run`` belongs to the run only. The ``config`` commands don't take
it: ``config set`` checks a value before writing anything, so a bad value
is never stored.

Reading the report
------------------

Pages
~~~~~

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Line
     - Meaning
   * - ``+ backlink  [Beta](/beta.md)``
     - Line added to the ``# Backlinks`` section.
   * - ``- backlink  [Beta](/beta.md)``
     - Line removed: the linking page no longer links here, or is gone.
   * - ``~ backlink  [Alpha One](/alpha.md)  title "Alpha" -> "Alpha One"``
     - Same link, new title: the linking page was renamed.
   * - ``~ front matter  adds k1, k2``
     - Missing keys would be added.
   * - ``~ front matter  key "old" -> "new"``
     - A value would change: a recased tag, a new ``date``, a new ``type``.
   * - ``~ mind map regenerated``
     - The mind map page would be rewritten.

``Pages without a type`` appears when pages have no ``type:``,
``TYPE_CHECK`` (``--type-check``) is on and no ``--default-type`` applies.
A real run would ask or fail; see :doc:`types`.

Tables
~~~~~~

``insert``, ``update`` and ``delete`` rows, grouped by table. An update
shows only the columns that change, as ``column old -> new``. Left out:

* the ``creation_datetime``/``update_datetime`` timestamps, which change on
  every touched row and would bury the real changes
* the ``config`` table (``LAST_RUN``, ``LAST_UPDATE``)

:doc:`internals` explains each table and column.

Ids differ between runs
~~~~~~~~~~~~~~~~~~~~~~~

A new page gets a fresh random id each time, so the ids in a dry run won't
match the ones the real run writes. Neither will ``date``, which is the time
of the run. Everything else will match.

Python
------

.. code-block:: python

   from markdown_linker.pipeline.dry_run import DryRunReport, render
   from markdown_linker.main import RunOptions, run

   report = DryRunReport()
   would = run(root, db_path, RunOptions(dry_run=True), report=report)
   print(render(report))

``would`` is the list of wiki paths that would be written. The
:doc:`git_hook` uses exactly this to check for unstaged edits before the
real run.
