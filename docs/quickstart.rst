Quick start
===========

From nothing to a cross-linked wiki with a commit hook, in six steps. Each
step links to the page with every detail.

1. Install
----------

.. code-block:: bash

   git clone https://github.com/DuckieNukeEm/markdown_linker
   cd markdown_linker
   ./install.sh           # or: ./install.sh --dev   (adds pytest, black, ...)

This makes ``.venv`` with three commands in ``.venv/bin``:
``markdown_linker``, ``markdown_linker-hook`` and ``mdpage``. Needs Python
3.10 or newer. ``VENV=~/venvs/wiki ./install.sh`` installs elsewhere.

2. Point it at the wiki
-----------------------

In the wiki's root folder, create ``.markdown_linker``:

.. code-block:: yaml

   SQLITE_DB_PATH: .git/backlinks.db
   ROOT_DIR: .

* ``SQLITE_DB_PATH`` is required. Under ``.git`` keeps it out of commits.
* ``ROOT_DIR`` is the folder ``/`` means in a link. It defaults to this
  file's folder.

Commands find this file by walking up from the current folder.
Every key: :doc:`configuration`.

3. Preview
----------

The first run touches almost every page: each gets ``id``, ``backlink``,
``lock``, ``type`` and ``date`` lines. Look first:

.. code-block:: bash

   markdown_linker --validate-database --dry-run

Nothing is written. How to read the report: :doc:`dry_run`.

4. Run it
---------

.. code-block:: bash

   markdown_linker --validate-database --default-type note

``--default-type note`` gives every untyped page ``type: note``. Leave it
out to leave them untyped, or use ``--type-check`` instead to be asked page
by page (:doc:`types`). The run ends with a summary,
here for a two-page wiki:

.. code-block:: text

   INFO markdown_linker.main: updated 2 page(s): +1 backlinks, -0 removed, 2 re-typed, 0 skipped

Every flag: :doc:`running`.

5. Install the hook
-------------------

.. code-block:: bash

   printf '#!/bin/sh\nexec markdown_linker-hook\n' > .git/hooks/pre-commit
   chmod +x .git/hooks/pre-commit

From now on every commit updates backlinks for the pages it touches. If you
turn on ``TYPE_CHECK``, also set ``DEFAULT_TYPE`` in ``.markdown_linker``,
or untyped pages block commits. Details: :doc:`git_hook`.

6. Optional extras
------------------

* A graph of the wiki in Wiki.js: :doc:`mind_map`.
* New pages from templates, search, links: :doc:`mdpage`.
* Broken links and orphan pages, and moving pages safely: :doc:`maintenance`.

.. note::

   Page arguments are wiki paths from ``ROOT_DIR``:
   ``markdown_linker /SlipBox/luck.md``. A path like
   ``Wiki/SlipBox/luck.md`` is *not* read relative to the current folder.
