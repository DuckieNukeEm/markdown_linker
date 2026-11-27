Page types
==========

Every page should say what kind of page it is:

.. code-block:: yaml

   type: note

The allowed values are in ``PAGE_TYPES``. The default list is ``note``,
``quote``, ``book``, ``landing``, ``recipe``, ``idea``, ``plan``,
``connection`` and ``howto``. Case and surrounding spaces don't matter. The
type is stored in the database and colours the page in the
:doc:`mind_map`.

When a page has no type
-----------------------

Before anything is written, every page the run reads is checked for a type.
Locked pages are skipped, since they are never written. A type that isn't in
``PAGE_TYPES`` is not "missing": that page keeps its value, gets a warning,
and is stored with no type.

What happens next depends on how you ran it:

``--ignore-type-check`` (or ``IGNORE_TYPE_CHECK: true``)
   Nothing. Untyped pages stay untyped.

``--default-type note`` (or ``DEFAULT_TYPE: note``)
   Every untyped page gets ``type: note``. No questions.

At a terminal, with neither of those
   You're asked, one page at a time::

     [1/3] /alpha.md  "Alpha" has no type
       1 note  2 quote  3 book  4 landing  5 recipe  6 idea  7 plan  8 connection  9 howto
     Type (number or name; Enter = skip this page; q = quit, nothing saved):

   Type a number or a name. Enter skips the page; it will be asked again
   next time. ``q`` (or Ctrl-D, or Ctrl-C) stops the run and nothing is
   saved, including answers you already gave.

No terminal (the git hook, cron, a pipe)
   The run stops before changing anything and exits with code 3. It says why
   and what to do:

   .. code-block:: text

      ERROR backlinks.main: run stopped, nothing was changed: 2 page(s) have no type and there is no terminal to ask for one:
        /alpha.md
        /beta.md
      Fix: add "type: <one of note, quote, book, landing, recipe, idea, plan, connection, howto>" to each page, or run with --default-type TYPE or --ignore-type-check (or set DEFAULT_TYPE / IGNORE_TYPE_CHECK in .backlinks).

   The message shows even with ``-q``.

``--default-type`` and ``--ignore-type-check`` can't be used together. If
both are set in your settings, ignoring wins.

``--dry-run`` never asks and never fails. It lists the untyped pages in its
report so you can see how many there are.
