mdpage
======

``mdpage`` is the second command installed with this package. It has three
subcommands:

``new``
   Write a page from a template.
``search``
   Find pages.
``link``
   Print a markdown link to a page.

The code is in ``src/mdpage/``: ``cli.py`` (arguments), ``new.py``,
``search.py`` and ``link.py``. It imports page parsing, front matter and path
helpers from ``markdown_linker`` instead of copying them, so pages ``mdpage``
writes are already in the form ``markdown_linker`` expects.

Exit codes, for all three:

0
   Success.
1
   An error, or ``search`` found nothing.
2
   Bad arguments (argparse).

Errors go to stderr as ``mdpage: error: ...``.

mdpage new
----------

Write a new page from a template, print its path, then open it in an editor.

.. code-block:: bash

   mdpage new Wiki/SlipBox --title "Luck in Life" --tags writing luck --type note

Every option:

.. code-block:: text

   $ mdpage new Wiki/SlipBox --title "Luck in Life" --tags writing luck \
         --type quote --citation APA --lock --no-backlink --force -N
   Wiki/SlipBox/luck_in_life.md

.. list-table::
   :header-rows: 1
   :widths: 24 18 16 42

   * - Option
     - Type
     - Default
     - Meaning
   * - ``LOCATION``
     - path (required)
     -
     - A path ending in ``.md`` is the file to write. Anything else is a
       folder: the file is named from ``--title`` (lowercase, ``_`` for spaces
       and punctuation, apostrophes dropped). Missing folders are created,
       with ``_`` in place of spaces.
   * - ``--title``
     - string
     - none
     - ``title:`` and the ``# heading``. Without it the heading is
       ``# Header``. Required when LOCATION is a folder.
   * - ``--tags``
     - one or more strings
     - none
     - Joined as ``tags: a, b``. ``--tags a b`` and ``--tags "a, b"`` are
       the same.
   * - ``--type``
     - string, one of the page types
     - empty
     - ``type:``. Case-insensitive. Allowed: the default types plus any
       ``PAGE_TYPES`` in the nearest ``.markdown_linker``. Also picks the body
       template.
   * - ``--citation``
     - letters only
     - ``AMA``
     - ``<citation class=...>``, uppercased. Only with ``--type quote``;
       anything else is an error.
   * - ``--lock`` / ``--no-lock``
     - flag
     - ``--no-lock``
     - ``lock: true`` / ``lock: false``.
   * - ``--backlink`` / ``--no-backlink``
     - flag
     - ``--backlink``
     - ``backlink: true`` / ``backlink: false``.
   * - ``--force``
     - flag
     - off
     - Replace an existing file. Without it, an existing file is an error
       and nothing is written.
   * - ``-N``, ``--no-open``
     - flag
     - off
     - Don't open the page. Otherwise it opens in ``$VISUAL``, else
       ``$EDITOR`` (may include options, e.g. ``code -w``), else
       ``xdg-open``. If the editor can't start, the page is still created,
       a warning is printed, and the exit code is 0.
   * - ``-h``, ``--help``
     - flag
     -
     - Print the help, then exit.

The page that call writes:

.. code-block:: text

   ---
   title: Luck in Life
   description:
   published: true
   date: 2026-12-27T11:38:15.983Z
   tags: writing, luck
   editor: markdown
   dateCreated: 2026-12-27T11:38:15.983Z
   id: 5ed28e93c0a94811ac762456ae692b26
   backlink: false
   lock: true
   type: quote
   ---

   # Luck in Life

   > Quote

   <citation class=APA>Citation</citation>

Every page gets the same front matter; only ``type:`` differs. ``date`` and
``dateCreated`` are the current UTC time, and ``id`` is a random
``uuid4().hex``. The body comes from ``src/mdpage/templates/``:

* ``quote.md`` for ``quote``
* ``recipe.md`` for ``recipe``
* ``default.md`` (the heading only) for anything else

Templates are plain text with two placeholders, ``{header}`` and
``{citation}``; edit them to change new pages.

All checks run before anything is written, so an error never leaves a
half-made file. Python entry point:
``mdpage.new.new_page(location, title, tags, page_type, citation, lock,
backlink, force) -> Path``.

mdpage search
-------------

Print a link for every page under a folder that matches all the terms.

.. code-block:: bash

   mdpage search Wiki luck skill

Every option:

.. code-block:: text

   $ mdpage search Wiki luck -a -t -g -b --root Wiki --db wiki.db
   [Luck in Life](/SlipBox/luck_in_life.md)

.. list-table::
   :header-rows: 1
   :widths: 24 18 16 42

   * - Option
     - Type
     - Default
     - Meaning
   * - ``LOCATION``
     - path (required)
     -
     - Folder to search, recursively. Hidden folders (``.git``) are skipped.
   * - ``TERM``
     - one or more strings (required)
     -
     - Case-insensitive. A page matches when every term appears in at least
       one chosen field; terms can be in different fields.
   * - ``-t``, ``--title``
     - flag
     - see below
     - Search titles. Read from the database.
   * - ``-g``, ``--tags``
     - flag
     - see below
     - Search tags. Read from the database.
   * - ``-b``, ``--body``
     - flag
     - off
     - Search page text. Reads the files, and needs no database. The
       ``# Backlinks`` section is not searched.
   * - ``-a``, ``--all``
     - flag
     - off
     - Title, tags and page text. Overrides the other three.
   * - ``--root``
     - path
     - ``ROOT_DIR`` from ``.markdown_linker``, else LOCATION
     - The wiki root, ``/`` in the printed links.
   * - ``--db``
     - path
     - ``SQLITE_DB_PATH`` from ``.markdown_linker``
     - The ``markdown_linker`` database. Opened read-only, never created.
   * - ``--json``
     - flag
     - off
     - Print ``[{"title": ..., "path": ...}, ...]`` instead of links. No
       match prints ``[]`` (exit 1). Not with ``--paths``.
   * - ``--paths``
     - flag
     - off
     - Print one wiki path per line instead of links. Not with ``--json``.
   * - ``-h``, ``--help``
     - flag
     -
     - Print the help, then exit.

With none of ``-t``, ``-g``, ``-b`` or ``-a``, the search uses titles and tags
(``-t -g``). Output is one ``[Title](/path.md)`` link per page, sorted by
title. No match prints nothing and exits 1.

Titles and tags are only as fresh as the last ``markdown_linker`` run. A page
created or retitled since then is found only by ``-b``. If titles or tags are
searched and there's no database, the command stops with an error; it never
returns an empty result in that case. The generated mind map page is always
skipped.

Python entry point: ``mdpage.search.search(location, root, terms, fields,
db_path) -> list[Hit]``, where ``Hit`` has ``path`` and ``title``.

mdpage link
-----------

Print a ready-to-paste link to one page.

.. code-block:: text

   $ mdpage link Wiki/SlipBox/luck_in_life.md
   [Luck in Life](/SlipBox/luck_in_life.md)

Every option:

.. code-block:: text

   $ mdpage link Wiki/SlipBox/luck_in_life.md --root Wiki
   [Luck in Life](/SlipBox/luck_in_life.md)

.. list-table::
   :header-rows: 1
   :widths: 24 18 16 42

   * - Option
     - Type
     - Default
     - Meaning
   * - ``MD_FILE``
     - path to a ``.md`` file (required)
     -
     - Must exist and be under the wiki root.
   * - ``--root``
     - path
     - ``ROOT_DIR`` from ``.markdown_linker``
     - The wiki root. With no ``--root`` and no ``.markdown_linker``, it's an
       error.
   * - ``-h``, ``--help``
     - flag
     -
     - Print the help, then exit.

The link text is the page's front-matter ``title``, or the file name without
``.md``. A path with spaces is wrapped as ``</a b.md>``, the same rule
``markdown_linker`` uses for backlinks sections
(``markdown_linker.markdown.format_link``).

Python entry point: ``mdpage.link.link_for(md_file, root) -> str``.

Generated reference
-------------------

``mdpage --help``, generated from the code on every docs build:

.. literalinclude:: _generated/mdpage_help.txt
   :language: text
