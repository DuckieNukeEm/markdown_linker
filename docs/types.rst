Page types
==========

Every page should say what kind of page it is with ``type:`` in its front
matter. The type is stored in the database, coloured in the
:doc:`mind_map`, listed by ``markdown_linker report`` when missing, and
picks the template in ``mdpage new``. The check is in
``src/markdown_linker/pipeline/page_type.py``.

Example
-------

.. code-block:: yaml

   ---
   title: Cake
   type: recipe
   ---

Default allowed types, generated from the code:

.. include:: _generated/default_types.txt

Case and surrounding spaces don't matter (``Note `` is ``note``).

Every option
------------

The four settings that control types, each set in ``.markdown_linker``:

.. code-block:: yaml

   PAGE_TYPES: [note, recipe, book]
   EXTRA_PAGE_TYPES: [car]
   DEFAULT_TYPE: note
   TYPE_CHECK: true

The same from the command line (the two lists have no flag; ``config set``
writes them to ``.markdown_linker``):

.. code-block:: bash

   markdown_linker config set "PAGE_TYPES=[note, recipe, book]" "EXTRA_PAGE_TYPES=[car]"
   markdown_linker --default-type note        # this run only
   markdown_linker --type-check               # or --no-type-check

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
   * - ``EXTRA_PAGE_TYPES``
     - list of strings
     - ``[]``
     - Added to ``PAGE_TYPES``, so the defaults stay. See
       :ref:`EXTRA_PAGE_TYPES <cfg-extra-page-types>`.
   * - ``DEFAULT_TYPE``, ``--default-type`` TYPE
     - one of ``PAGE_TYPES``
     - none
     - Every untyped page the run reads gets this type, without asking.
       Applies whether or not ``TYPE_CHECK`` is on.
   * - ``TYPE_CHECK``, ``--type-check`` / ``--no-type-check``
     - bool / flag
     - ``false``
     - ``true``: every untyped page must get a type (asked, or exit 3 with
       no terminal). ``false``: untyped pages stay untyped.

``IGNORE_TYPE_CHECK`` and ``--ignore-type-check`` were replaced by
``TYPE_CHECK`` and ``--no-type-check``. The check is now off unless you turn
it on; the old names are errors that name the new ones.

When a page has no type
-----------------------

Before anything is written, every page the run reads is checked. Locked
pages are skipped, since they're never written. What happens next:

=================================  ==========================================
Situation                          Result
=================================  ==========================================
``DEFAULT_TYPE`` is set            Each untyped page gets it. No questions.
``TYPE_CHECK`` off (the default)   Nothing. Untyped pages stay untyped.
``TYPE_CHECK`` on, at a terminal   You're asked, page by page (below).
``TYPE_CHECK`` on, no terminal     The run stops (hook, cron, a pipe),
                                   changes nothing, exit 3.
``--dry-run``                      Never asks, never fails; with
                                   ``TYPE_CHECK`` on, the report lists the
                                   untyped pages.
=================================  ==========================================

A type that isn't in ``PAGE_TYPES`` doesn't count as missing: the page keeps
its value, a warning is logged, and the database stores no type.

The prompt
~~~~~~~~~~

.. code-block:: text

   [1/3] /Cars/chevy.md  "Chevy" has no type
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

   ERROR markdown_linker.main: run stopped, nothing was changed: 3 page(s) have no type and there is no terminal to ask for one:
     /Cars/chevy.md
     /Cars/honda.md
     /beta.md
   Fix: add "type: <one of note, quote, book, landing, recipe, idea, plan, connection, howto, chapter>" to each page, or run with --default-type TYPE or --no-type-check (or set DEFAULT_TYPE, or TYPE_CHECK: false, in .markdown_linker).

Exit code 3. It prints even with ``-q``. In the :doc:`git_hook` it blocks
the commit.

Python
------

``page_type.assign_types(pages, page_types, *, default=None, check=True,
ask=None)`` does the check and returns the pages still untyped (skipped at
the prompt, or all of them when ``check`` is false and there's no
``default``). The CLI passes ``ask`` only when stdin and stderr are both a terminal, so
from Python, with ``type_check=True``, untyped pages raise
``MissingTypeError`` unless you pass ``default_type`` or ``ask`` (see
:doc:`running`).
