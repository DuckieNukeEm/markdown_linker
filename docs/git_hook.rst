The git hook
============

``markdown_linker-hook`` is a git pre-commit hook. On every commit it runs
``markdown_linker`` on the staged pages and stages what it rewrote, so
backlinks land in the same commit as the change that caused them. The code
is ``src/markdown_linker/hook.py``.

Example
-------

Set up the wiki's repository: write ``.markdown_linker``, install the hook,
and seed the database, in one command (run from the repository that holds
``wiki/``):

.. code-block:: bash

   markdown_linker init --root wiki --db wiki.db

Or install just the hook, when ``.markdown_linker`` and the database
already exist:

.. code-block:: bash

   markdown_linker hook install

The hook it writes runs the Python that installed it, by absolute path, so
the virtualenv doesn't need to be active when git runs:

.. code-block:: sh

   #!/bin/sh
   # installed by markdown_linker hook install
   exec "/opt/ml/.venv/bin/python" -m markdown_linker.hook "$@"

Then commit as usual. Here ``beta.md`` gains a link to ``Food/Cake.md``:

.. code-block:: text

   $ git add wiki/beta.md && git commit -m 'beta links cake'
   INFO markdown_linker.book.book: would update /Food/Cake.md
   INFO markdown_linker.main: would update 1 page(s): +1 backlinks, -0 removed, 0 re-typed, 0 skipped
   INFO markdown_linker.book.book: updated /Food/Cake.md
   INFO markdown_linker.main: updated 1 page(s): +1 backlinks, -0 removed, 0 re-typed, 0 skipped
   INFO markdown_linker.hook: updated and staged 1 page(s)
   [master 4a6b4ce] beta links cake
    2 files changed, 3 insertions(+), 2 deletions(-)

``Cake.md`` got its backlink (``- [Beta](/beta.md)``) in the same commit.

Every option
------------

markdown_linker init
~~~~~~~~~~~~~~~~~~~~

.. code-block:: bash

   markdown_linker init --root wiki --db wiki.db --no-hook --no-run --force

.. list-table::
   :header-rows: 1
   :widths: 22 14 22 42

   * - Option
     - Type
     - Default
     - Meaning
   * - ``--root``
     - path
     - ``.``
     - Wiki root, from the current folder. Written relative to
       ``.markdown_linker``'s folder.
   * - ``--db``
     - path
     - ``.git/markdown_linker.db`` (``markdown_linker.db`` outside git)
     - Database path, from the current folder. Written relative to
       ``.markdown_linker``'s folder when it's inside it, else absolute.
   * - ``--no-hook``
     - flag
     - off
     - Don't install the pre-commit hook.
   * - ``--no-run``
     - flag
     - off
     - Don't run over every page afterwards.
   * - ``--force``
     - flag
     - off
     - Replace an existing ``.markdown_linker`` and a pre-commit hook that
       markdown_linker didn't write.
   * - ``-h``, ``--help``
     - flag
     -
     - Print the help, then exit.

What ``init`` does, in order:

1. Writes ``.markdown_linker`` with ``SQLITE_DB_PATH`` and ``ROOT_DIR``, at
   the top of the git repository (so the hook finds it), or in the current
   folder outside git. An existing one is left alone, with exit code 1,
   unless ``--force``.
2. Installs the hook (below). Outside git it warns and skips this.
3. Runs ``markdown_linker --validate-database`` and returns its exit code.
   If the run fails (two pages sharing an ``id``, say), the setup is kept:
   fix the problem and run ``markdown_linker --validate-database``.

markdown_linker hook install
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: bash

   markdown_linker hook install --force
   markdown_linker hook install --github-action --force

.. list-table::
   :header-rows: 1
   :widths: 22 14 14 50

   * - Option
     - Type
     - Default
     - Meaning
   * - ``--github-action``
     - flag
     - off
     - Write ``.github/workflows/markdown_linker.yml`` instead of the local
       hook. See `Edits made in Wiki.js`_.
   * - ``--force``
     - flag
     - off
     - Replace a file in the way. Without it, a pre-commit hook markdown_linker
       didn't write (no marker comment), or any existing workflow file, is
       left alone with exit code 1. Its own hook is always replaced.
   * - ``-h``, ``--help``
     - flag
     -
     - Print the help, then exit.

The hook goes where git looks for it: ``.git/hooks/pre-commit``, or under
``core.hooksPath`` when that's set. Outside a git repository the command
exits 1.

markdown_linker-hook
~~~~~~~~~~~~~~~~~~~~

What the installed hook runs. To pass ``-q``, edit the hook's last line:

.. code-block:: sh

   exec "/opt/ml/.venv/bin/python" -m markdown_linker.hook -q "$@"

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
      stash them first: wiki/Cars/honda.md``
2     Two pages share an ``id``.
3     ``TYPE_CHECK`` is on and a staged page has no ``type:``. Fix the
      page, set ``DEFAULT_TYPE``, or turn ``TYPE_CHECK`` off (:doc:`types`).
====  ========================================================================

The pre-commit framework
------------------------

If the wiki already uses `pre-commit <https://pre-commit.com>`_, add this
to its ``.pre-commit-config.yaml`` instead of installing the hook:

.. code-block:: yaml

   repos:
     - repo: https://github.com/DuckieNukeEm/markdown_linker
       rev: main          # better: a tag or commit
       hooks:
         - id: markdown-linker

The entry is ``.pre-commit-hooks.yaml`` in this repository. It runs
``markdown_linker-hook`` once per commit (not per file), on every commit:
the framework's file filter would miss commits that only delete pages. The
hook returns at once when no wiki page is staged. Seed the database first with
``markdown_linker --validate-database``.

Edits made in Wiki.js
---------------------

The hook only sees commits made on your machine. Pages edited in the Wiki.js
editor reach git through Wiki.js's own git sync, so no hook runs. For those,
install a GitHub Action:

.. code-block:: text

   $ markdown_linker hook install --github-action
   INFO markdown_linker.install: wrote ~/.github/workflows/markdown_linker.yml; commit and push it to turn it on

On every push it:

1. checks the repository out and installs markdown_linker from GitHub;
2. runs ``markdown_linker --validate-database`` on a throw-away database
   (``$RUNNER_TEMP``), so the result depends only on the pages;
3. commits any rewritten pages as ``markdown_linker: update backlinks`` and
   pushes. Wiki.js pulls them on its next sync.

A push made by the action doesn't start another run, and a run that changes
nothing commits nothing. It needs ``.markdown_linker`` committed (for
``ROOT_DIR`` and the other settings). With ``TYPE_CHECK: true`` and no
``DEFAULT_TYPE``, an untyped page makes the run fail (exit 3) and nothing is
committed. Edit the workflow file to pin a version or change the Python.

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
