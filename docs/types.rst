Page types
==========

Every page should say what kind of page it is with ``type:`` in its front
matter. The type is stored in the database, coloured in the
:doc:`mind_map`, listed by ``markdown_linker report`` when missing, and
picks the template in ``mdpage new``. The check is in
``src/markdown_linker/page_type.py``.

Example
-------

.. code-block:: yaml

   ---
   title: Luck in Life
   type: note
   ---

Default allowed types, generated from the code:

.. include:: _generated/default_types.txt

Case and surrounding spaces don't matter (``Note `` is ``note``).

Every option
------------

The three settings that control types, each set in ``.markdown_linker``:

.. code-block:: yaml

   PAGE_TYPES: [note, quote, essay]
   DEFAULT_TYPE: note
   IGNORE_TYPE_CHECK: false

The same from the command line (``PAGE_TYPES`` has no flag):

.. code-block:: bash

   markdown_linker --config "PAGE_TYPES=[note, quote, essay]"
   markdown_linker --default-type note        # or: --ignore-type-check
   markdown_linker --no-ignore-type-check     # turn a stored true off

.. list-table::
   :header-rows: 1
   :widths: 28 20 14 38

   * - Setting / flag
     - Type
     - Default
     - Meaning
   * - ``PAGE_TYPES``
     - list of strings
     - the list above
     - Allowed values. *Replaces* the default list. See
       :ref:`PAGE_TYPES <cfg-page-types>`.
   * - ``DEFAULT_TYPE``, ``--default-type TYPE``
     - one of ``PAGE_TYPES``
     - none
     - Every untyped page the run reads gets this type, without asking.
   * - ``IGNORE_TYPE_CHECK``, ``--ignore-type-check`` /
       ``--no-ignore-type-check``
     - bool / flag
     - ``false``
     - ``true``: leave untyped pages alone. No prompt, no failure.

``--default-type`` and ``--ignore-type-check`` can't be given together (exit
2). If both are set in settings, ignoring wins.

When a page has no type
-----------------------

Before anything is written, every page the run reads is checked. Locked
pages are skipped, since they're never written. What happens next:

=================================  ==========================================
Situation                          Result
=================================  ==========================================
``IGNORE_TYPE_CHECK`` is true      Nothing. Untyped pages stay untyped.
``DEFAULT_TYPE`` is set            Each untyped page gets it. No questions.
At a terminal, neither set         You're asked, page by page (below).
No terminal (hook, cron, a pipe)   The run stops, changes nothing, exit 3.
``--dry-run``                      Never asks, never fails; the report lists
                                   the untyped pages.
=================================  ==========================================

A type that isn't in ``PAGE_TYPES`` doesn't count as missing: the page keeps
its value, a warning is logged, and the database stores no type.

The prompt
~~~~~~~~~~

.. code-block:: text

   [1/3] /alpha.md  "Alpha" has no type
     1 note  2 quote  3 book  4 landing  5 recipe  6 idea  7 plan  8 connection  9 howto  10 chapter
   Type (number or name; Enter = skip this page; q = quit, nothing saved):

==================  ========================================================
Input               Effect
==================  ========================================================
a number            That type from the list.
a name              That type (case-insensitive).
Enter               Skip this page; it's asked again next run.
``q``, Ctrl-D,      Stop the run. Nothing is saved, including answers
Ctrl-C              already given.
anything else       ``not a type: ...``, then asks again.
==================  ========================================================

The prompt goes to stderr, so stdout stays clean.

No terminal
~~~~~~~~~~~

.. code-block:: text

   ERROR markdown_linker.main: run stopped, nothing was changed: 1 page(s) have no type and there is no terminal to ask for one:
     /eps.md
   Fix: add "type: <one of note, quote, book, landing, recipe, idea, plan, connection, howto, chapter>" to each page, or run with --default-type TYPE or --ignore-type-check (or set DEFAULT_TYPE / IGNORE_TYPE_CHECK in .markdown_linker).

Exit code 3. It prints even with ``-q``. In the :doc:`git_hook` it blocks
the commit.

Python
------

``page_type.assign_types(pages, page_types, *, default=None, ignore=False,
ask=None)`` does the check and returns the pages still untyped (skipped at
the prompt). The CLI passes ``ask`` only when stdin and stderr are both a terminal, so
from Python, untyped pages raise ``MissingTypeError`` unless
you pass ``default_type``, ``ignore_type_check`` or ``ask`` (see
:doc:`running`).
