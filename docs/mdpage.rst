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

   mdpage new wiki/Food/Cake.md --title Cake --tags food baking --type recipe

Every option:

.. code-block:: text

   $ mdpage new "wiki/Books/pride and prejudice.md" --title "Pride and Prejudice" \
         --tags books classic --type quote --citation APA --lock --no-backlink --force -N
   wiki/Books/pride and prejudice.md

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
     - ``DEFAULT_TYPE``, else empty
     - ``type:``. Case-insensitive. Allowed: ``PAGE_TYPES`` plus
       ``EXTRA_PAGE_TYPES``, read the way a run reads them
       (``.markdown_linker``, then the database's ``config`` table). Also
       picks the body template.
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
   title: Pride and Prejudice
   description:
   published: true
   date: 2026-12-28T18:30:54.614Z
   tags: books, classic
   editor: markdown
   dateCreated: 2026-12-28T18:30:54.614Z
   id: 1d8c0828e6a649cfadfc7002c878e18f
   backlink: false
   lock: true
   type: quote
   ---

   # Pride and Prejudice

   > Quote

   <citation class=APA>Citation</citation>

Every page gets the same front matter; only ``type:`` differs. ``date`` and
``dateCreated`` are the current UTC time, and ``id`` is a random
``uuid4().hex``.

Body templates
~~~~~~~~~~~~~~

The body is the first of these that exists (``<type>`` is the page's type,
or ``default`` when it has none):

1. ``TEMPLATES_DIR/<type>.md``, your own
   (:ref:`TEMPLATES_DIR <cfg-templates-dir>`)
2. the packaged ``<type>.md``: ``quote.md`` and ``recipe.md`` exist
3. ``TEMPLATES_DIR/default.md``
4. the packaged ``default.md``: the heading only

``TEMPLATES_DIR`` is a folder, relative to ``.markdown_linker``. If it's set
but isn't a folder, ``new`` stops with an error and writes nothing.

.. code-block:: text

   $ cat .markdown_linker
   SQLITE_DB_PATH: wiki.db
   ROOT_DIR: wiki
   TEMPLATES_DIR: tpl
   DEFAULT_TYPE: recipe
   $ cat tpl/recipe.md
   {header}

   Tags: {tags} | Type: {type} | Made: {date} | {nope}
   $ mdpage new wiki/Food/Cookies.md --title Cookies --tags food Baking -N
   wiki/Food/Cookies.md

The body of ``wiki/Food/Cookies.md`` (its ``type:`` is ``recipe``, from
``DEFAULT_TYPE``):

.. code-block:: markdown

   # Cookies

   Tags: food, Baking | Type: recipe | Made: 2026-12-28 | {nope}

Placeholders, filled in every template:

===============  ============================================================
Placeholder      Becomes
===============  ============================================================
``{header}``     ``# <title>``, or ``# Header`` with no ``--title``
``{title}``      the title, or nothing
``{tags}``       ``a, b``, or nothing
``{type}``       the type, or nothing
``{date}``       today (UTC), ``YYYY-MM-DD``
``{citation}``   the ``--citation`` style, uppercased (``AMA`` by default)
===============  ============================================================

Anything else in braces, like ``{nope}``, is left as written.

All checks run before anything is written, so an error never leaves a
half-made file. Bad settings (a bad value or an unknown key in
``.markdown_linker`` or the database) are an error too. Python entry
point: ``mdpage.new.new_page(location, title, tags, page_type, citation,
lock, backlink, force) -> Path``.

mdpage search
-------------

Print a link for every page under a folder (by default the whole wiki) that
matches all the terms.

.. code-block:: bash

   mdpage search cake                  # the whole wiki (ROOT_DIR)
   mdpage search wiki/Food cake        # only under wiki/Food

Every option:

.. code-block:: text

   $ mdpage search wiki cake -a -t -g -b --root wiki --db wiki.db
   [Cake](/Food/Cake.md)
   [Cookies](/Food/Cookies.md)

Cookies matches through its body (``-b``): it links to ``Cake.md``.

.. list-table::
   :header-rows: 1
   :widths: 24 18 16 42

   * - Option
     - Type
     - Default
     - Meaning
   * - ``LOCATION``
     - path (optional)
     - ``--root``, else ``ROOT_DIR``
     - Folder to search, recursively. Hidden folders (``.git``) are skipped.
       The first word is ``LOCATION`` only if it's an existing folder *and*
       more words follow; otherwise every word is a term. With no
       ``LOCATION`` and no wiki root, it's an error.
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
(``-t -g``). Output is one link per page (``[Cake](/Food/Cake.md)``), sorted by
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

   $ mdpage link "wiki/Books/pride and prejudice.md"
   [Pride and Prejudice](</Books/pride and prejudice.md>)

Every option:

.. code-block:: text

   $ mdpage link "/Books/pride and prejudice.md" --root wiki
   [Pride and Prejudice](</Books/pride and prejudice.md>)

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
``.md``. A path with spaces is wrapped as ``</Books/pride and prejudice.md>``, the same rule
``markdown_linker`` uses for backlinks sections
(``markdown_linker.markdown.format_link``).

Python entry point: ``mdpage.link.link_for(md_file, root) -> str``.

Generated reference
-------------------

``mdpage --help``, generated from the code on every docs build:

.. literalinclude:: _generated/mdpage_help.txt
   :language: text
