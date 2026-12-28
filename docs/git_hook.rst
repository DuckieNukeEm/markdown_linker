The git hook
============

``markdown_linker-hook`` is a git pre-commit hook. On every commit it runs
``markdown_linker`` on the staged pages and stages what it rewrote, so
backlinks land in the same commit as the change that caused them. The code
is ``src/markdown_linker/hook.py``.

Example
-------

Install it in the wiki's repository and seed the database once:

.. code-block:: bash

   printf '#!/bin/sh\nexec markdown_linker-hook\n' > .git/hooks/pre-commit
   chmod +x .git/hooks/pre-commit
   markdown_linker --validate-database

``markdown_linker-hook`` must be on ``PATH`` when git runs (activate the
venv, or write the full path, e.g. ``/opt/ml/.venv/bin/markdown_linker-hook``,
into the hook).

Then commit as usual. ``delta.md`` links to ``beta.md``:

.. code-block:: text

   $ git add w/delta.md && git commit -m 'add delta'
   INFO markdown_linker.book.book: would update /delta.md
   INFO markdown_linker.book.book: would update /beta.md
   INFO markdown_linker.main: would update 2 page(s): +1 backlinks, -0 removed, 0 re-typed, 0 skipped
   INFO markdown_linker.book.book: updated /delta.md
   INFO markdown_linker.book.book: updated /beta.md
   INFO markdown_linker.main: updated 2 page(s): +1 backlinks, -0 removed, 0 re-typed, 0 skipped
   INFO markdown_linker.hook: updated and staged 2 page(s)
   [master 8443820] add delta
    2 files changed, 12 insertions(+), 1 deletion(-)

``beta.md`` got its backlink in the same commit.

Every option
------------

.. code-block:: bash

   printf '#!/bin/sh\nexec markdown_linker-hook -q\n' > .git/hooks/pre-commit

.. list-table::
   :header-rows: 1
   :widths: 22 14 14 50

   * - Option
     - Type
     - Default
     - Meaning
   * - ``-q``, ``--quiet``
     - flag
     - off
     - Only print problems. Errors still print and still block the commit.
   * - ``-h``, ``--help``
     - flag
     -
     - Print the help, then exit.

The hook takes no other flags. Everything else comes from settings, found
the usual way starting at the repository root (:doc:`configuration`):

=======================  ====================================================
Setting                  Used by the hook
=======================  ====================================================
``SQLITE_DB_PATH``       yes (required)
``ROOT_DIR``             yes; staged files outside it are ignored
``BACKLINK_FILE_TYPES``  yes; other staged files are ignored
``TAG_CASE``             yes
``PAGE_TYPES``           yes
``EXTRA_PAGE_TYPES``     yes
``DEFAULT_TYPE``         yes
``TYPE_CHECK``           yes
``MINDMAP_PAGE_LOC``     yes; the mind map page is staged when it changes
``CHANGE_ONLY``          no; the staged files decide
=======================  ====================================================

Put ``.markdown_linker`` in the repository root. The hook can't prompt, so
with ``TYPE_CHECK: true`` an untyped staged page blocks the commit unless
``DEFAULT_TYPE`` is set. With the default (``TYPE_CHECK: false``) untyped
pages never block.

What happens on commit
----------------------

1. Read the staged files (``git diff --cached``). Added and modified pages
   are read; deleted pages are passed as ``--deleted``; a renamed page
   counts as both (old path deleted, new path read). No staged pages: exit
   0 at once.
2. Dry run. If a page it would rewrite has unstaged edits, stop (exit 1)
   so it never commits half your work.
3. Real run, then ``git add`` every page it wrote.

Nothing is written or staged when the hook stops.

Why a commit gets blocked
-------------------------

====  ========================================================================
Exit  Cause, with the message
====  ========================================================================
1     A bad setting, a git error, or unstaged edits:
      ``these pages would be rewritten but have unstaged edits; stage or
      stash them first: w/beta.md``
2     Two pages share an ``id``.
3     ``TYPE_CHECK`` is on and a staged page has no ``type:``. Fix the
      page, set ``DEFAULT_TYPE``, or turn ``TYPE_CHECK`` off (:doc:`types`).
====  ========================================================================

To commit once without the hook:

.. code-block:: bash

   git commit --no-verify

Things to know
--------------

* Moving a page with ``git mv`` updates the database and backlinks
  sections, but not the links in other pages' text. Use
  ``markdown_linker move`` (:doc:`maintenance`) to rewrite those too.
* Work done outside commits (pages edited and not committed, files changed
  by other tools) isn't seen until it's committed, or until you run
  ``markdown_linker --validate-database``.

Python
------

``markdown_linker.hook.main(argv=None) -> int`` is the entry point; it
returns the exit code. ``staged_changes(repo)`` returns the
``(changed, deleted)`` paths it reads from git.

Generated reference
-------------------

.. literalinclude:: _generated/hook_help.txt
   :language: text
