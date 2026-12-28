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

2. Set it up
------------

In the git repository that holds the wiki's folder, ``wiki``:

.. code-block:: text

   $ markdown_linker init --root wiki --no-run
   INFO markdown_linker.install: wrote ~/.markdown_linker
   INFO markdown_linker.install: installed the pre-commit hook: ~/.git/hooks/pre-commit

That writes ``.markdown_linker`` at the top of the repository:

.. code-block:: yaml

   SQLITE_DB_PATH: .git/markdown_linker.db
   ROOT_DIR: wiki

* ``SQLITE_DB_PATH`` is required. Under ``.git`` keeps it out of commits.
* ``ROOT_DIR`` is the folder ``/`` means in a link: the folder you ran
  ``init`` in, or ``--root DIR``.

It also installs the pre-commit hook. Commands find ``.markdown_linker`` by
walking up from the current folder. ``--no-run`` skips the first run, so you
can preview it. Every ``init`` option: :doc:`git_hook`. Every key:
:doc:`configuration`.

3. Preview
----------

The first run touches almost every page: each gets ``id``, ``backlink``,
``lock`` and ``date`` lines. Look first:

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
here for the eight-page example wiki (see :doc:`running`):

.. code-block:: text

   INFO markdown_linker.main: updated 8 page(s): +7 backlinks, -0 removed, 3 re-typed, 0 skipped

``markdown_linker init`` without ``--no-run`` does steps 2 and 4 in one go
(without ``--default-type``). Every flag: :doc:`running`.

5. Commit as usual
------------------

From now on every commit updates backlinks for the pages it touches. If you
turn on ``TYPE_CHECK``, also set ``DEFAULT_TYPE`` in ``.markdown_linker``,
or untyped pages block commits. Details: :doc:`git_hook`.

6. Optional extras
------------------

* Pages edited in the Wiki.js editor: ``markdown_linker hook install
  --github-action`` (:doc:`git_hook`).
* A graph of the wiki in Wiki.js: :doc:`mind_map`.
* New pages from templates, search, links: :doc:`mdpage`.
* Broken links and orphan pages, and moving pages safely: :doc:`maintenance`.

.. note::

   Page arguments are file paths or wiki paths:
   ``markdown_linker wiki/Food/Cake.md`` (from the current folder) and
   ``markdown_linker /Food/Cake.md`` (from ``ROOT_DIR``) are the same
   page.
