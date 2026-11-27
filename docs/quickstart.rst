Quick start
===========

Install
-------

From the repository:

.. code-block:: bash

   ./install.sh

That makes ``.venv`` and puts ``backlinks`` and ``backlinks-hook`` in
``.venv/bin``. Add ``--dev`` for the test and lint tools.

Point it at your wiki
---------------------

Create a file called ``.backlinks`` in the folder you run commands from (or
any folder above it). It is YAML and needs one line: where to keep the
database.

.. code-block:: yaml

   SQLITE_DB_PATH: .git/backlinks.db
   ROOT_DIR: .

``ROOT_DIR`` is the wiki root, the folder that ``/`` means in a link like
``[Beta](/beta.md)``. It defaults to the folder ``.backlinks`` is in. Keeping
the database under ``.git`` keeps it out of your commits.

Look before you leap
--------------------

The first run edits almost every page, because each page gets ``id``,
``backlink``, ``lock`` and ``type`` lines. See what it would do first:

.. code-block:: bash

   backlinks --validate-database --dry-run

``--validate-database`` means "every page, and clean up anything stale".
``--dry-run`` writes nothing and prints a report. :doc:`dry_run` explains how
to read it.

Run it
------

.. code-block:: bash

   backlinks --validate-database

If some pages have no ``type:`` you will be asked for one, page by page. To
give them all the same type instead, add ``--default-type note``. See
:doc:`types`.

After that, plain ``backlinks`` re-reads every page, and ``backlinks
some/page.md`` reads one. Most people then install the :doc:`git_hook` and
stop running it by hand.

.. note::

   Page arguments are wiki paths, measured from ``ROOT_DIR``:
   ``backlinks /SlipBox/luck.md``. A path like ``Wiki/SlipBox/luck.md`` is
   *not* read relative to your current folder.
