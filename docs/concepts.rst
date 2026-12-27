How it thinks about your wiki
=============================

Pages and links
---------------

A *page* is one ``.md`` file under ``ROOT_DIR``. A *link* is markdown's
``[title](path)``. Paths start with ``/``, meaning the wiki root, the way
Wiki.js writes them: ``[Beta](/notes/beta.md)``.

Only links to other pages in the wiki matter. Web links are recorded but
never produce a backlink. Links inside code blocks and inline code are
ignored.

The backlinks section
---------------------

If page A links to page B, B gets a line under ``# Backlinks``:

.. code-block:: markdown

   # Backlinks

   - [Alpha](/alpha.md)

That section is the only part of a page's body the tool writes. It runs from
the ``# Backlinks`` heading to the next top-level heading or the end of the
file. Entries are sorted by title. When the last link to a page goes away,
the section goes too. A backlink to a page that no longer exists is dropped.

Front matter
------------

The block between the ``---`` lines at the top of a page. The tool reads it
and adds what is missing. Lines it already has are written back exactly as
you wrote them.

``id``
   A random 32-character id, added once and never changed. The database
   tracks pages by id, not by path. Two pages with the same id stop the run
   before anything changes (exit code 2). This happens when you copy a page
   to start a new one; delete the copied ``id:`` line.

   Moving a page does not fix links to it in other pages' text. Those still
   point at the old path until you edit them.

``backlink``
   ``false`` means "never give this page a backlinks section". Any section it
   has is removed. Default ``true``.

``lock``
   ``true`` means "never write this file". The page's links are still
   recorded. A locked page that is missing ``id``, ``backlink`` or ``lock``
   is skipped with a warning, because it can't be fixed without writing it.
   Default ``false``.

``type``
   What kind of page it is: ``note``, ``quote``, ``book``... See
   :doc:`types`.

``tags``
   Comma-separated, as Wiki.js writes them. Stored per page in the database
   and drawn in the :doc:`mind_map`. ``TAG_CASE`` can recase them (see
   :doc:`configuration`).

A page whose front matter is not valid YAML is skipped with a warning naming
the file. The usual cause is a missing space after a colon, as in
``id:30a8...`` instead of ``id: 30a8...``.

What gets written, and when
---------------------------

A file is only written if something in it changes. When it is, its ``date:``
is set to the time of the run, the same as a save in Wiki.js. The run decides which
pages to read:

* ``backlinks`` reads every page.
* ``backlinks /a.md /b.md`` reads just those, plus any page it has to add a
  backlink to.
* ``--change-only`` reads pages modified since the last run.
* ``--validate-database`` reads every page and also forgets pages that are
  no longer on disk.

Deleted or moved pages: pass the old paths with ``--deleted``, or let
``--validate-database`` find them. The :doc:`git_hook` does this for you.
