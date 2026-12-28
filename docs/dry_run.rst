Dry runs
========

``--dry-run`` does a whole run against an in-memory copy of the database,
prints what *would* change, and throws the copy away. No page is written.
The database file isn't touched, and isn't created if it doesn't exist. The
report code is ``src/markdown_linker/dry_run.py``.

Example
-------

A two-page wiki where ``alpha.md`` links to ``beta.md``, first run (ids
shortened):

.. code-block:: text

   $ markdown_linker --dry-run
   INFO markdown_linker.book.book: would update /alpha.md
   INFO markdown_linker.book.book: would update /beta.md
   INFO markdown_linker.main: would update 2 page(s): +1 backlinks, -0 removed, 0 re-typed, 0 skipped
   DRY RUN: no pages written, no database changes kept.

   Pages: 2 would change
     /alpha.md
       ~ front matter  adds backlink, date, id, lock
     /beta.md
       + backlink  [Alpha](/alpha.md)
       ~ front matter  adds backlink, date, id, lock

   Pages without a type: 2 (a real run would ask, or fail without a terminal)
     /alpha.md
     /beta.md

   Tables: 6 rows would change
     md_tracker
       insert  unique_id=014a...  file_path=/beta.md  title=Beta  tags=writing  type=None  edit_date=2026-12-27T17:01:30.399Z  links_nbr=0  backlinks_nbr=1
       insert  unique_id=84c5...  file_path=/alpha.md  title=Alpha  tags=writing  type=None  edit_date=2026-12-27T17:01:30.399Z  links_nbr=1  backlinks_nbr=0
     linkage
       insert  source_id=014a...  source_to_target_link=/alpha.md  is_backlink=1  target_id=84c5...  status=Valid  can_backlink=0
       insert  source_id=84c5...  source_to_target_link=/beta.md  is_backlink=0  target_id=014a...  status=Valid  can_backlink=1
     page_tag
       insert  page_id=014a...  tag=writing
       insert  page_id=84c5...  tag=writing

The log lines go to stderr; the report goes to stdout, so
``markdown_linker --dry-run > plan.txt`` saves just the report.

Every option
------------

``--dry-run`` combines with every run flag; the report shows what that run
would do. ``-q`` hides the log lines but not the report:

.. code-block:: text

   $ markdown_linker /gamma.md --root w --db wiki.db --deleted /old.md \
         --types .md --no-change-only --tag-case lower \
         --mindmap-page-loc Mind_Map.md --default-type note --dry-run -q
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

.. warning::

   ``--dry-run`` is ignored by ``--config``, ``--del-config`` and
   ``--wikijs-snippet``. ``markdown_linker --config TAG_CASE=upper --dry-run``
   *stores* the value.

Reading the report
------------------

Pages
~~~~~

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Line
     - Meaning
   * - ``+ backlink  [T](/p.md)``
     - Line added to the ``# Backlinks`` section.
   * - ``- backlink  [T](/p.md)``
     - Line removed: the linking page no longer links here, or is gone.
   * - ``~ backlink  [New](/p.md)  title "Old" -> "New"``
     - Same link, new title: the linking page was renamed.
   * - ``~ front matter  adds k1, k2``
     - Missing keys would be added.
   * - ``~ front matter  key "old" -> "new"``
     - A value would change: a recased tag, a new ``date``, a new ``type``.
   * - ``~ mind map regenerated``
     - The mind map page would be rewritten.

``Pages without a type`` appears when pages have no ``type:`` and neither
``--default-type`` nor ``--ignore-type-check`` applies. A real run would ask
or fail; see :doc:`types`.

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

   from markdown_linker.dry_run import DryRunReport, render
   from markdown_linker.main import RunOptions, run

   report = DryRunReport()
   would = run(root, db_path, RunOptions(dry_run=True), report=report)
   print(render(report))

``would`` is the list of wiki paths that would be written. The
:doc:`git_hook` uses exactly this to check for unstaged edits before the
real run.
