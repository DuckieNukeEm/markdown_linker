mdpage
======

A second command, installed alongside ``backlinks``, for the everyday jobs:
starting a page, finding one, and linking to one.

New page
--------

.. code-block:: bash

   mdpage new Wiki/SlipBox --title "Luck in Life" --tags writing luck --type note

This writes ``Wiki/SlipBox/luck_in_life.md`` and prints the path. Give a
folder and the file is named from the title, lowercased with underscores.
Give a path ending in ``.md`` and that's the file. Any folder ``mdpage`` has
to create gets underscores instead of spaces; folders that already exist are
left as they are.

Every page starts with the same front matter, already in the form
``backlinks`` expects, so ``backlinks`` won't need to rewrite it:

.. code-block:: yaml

   ---
   title: Luck in Life
   description:
   published: true
   date: 2026-11-27T17:00:00.123Z
   tags: writing, luck
   editor: markdown
   dateCreated: 2026-11-27T17:00:00.123Z
   id: 4b349cb446a54019842c3a15b3d8a89e
   backlink: true
   lock: false
   type: note
   ---

The body depends on ``--type``:

``quote``
   A heading, ``> Quote`` and ``<citation class=AMA>Citation</citation>``.
   ``--citation APA`` changes the class.
``recipe``
   A heading, servings and time, then Ingredients, Instructions, Notes and
   Links, the layout used in ``Recipes/``.
anything else
   Just the heading.

The heading is ``# <title>``, or ``# Header`` without ``--title``.

Other options: ``--lock`` and ``--no-backlink`` (defaults ``lock: false`` and
``backlink: true``), and ``--force`` to replace an existing file. Without
``--force``, ``mdpage`` refuses to overwrite.

``--type`` must be one of the page types, including any ``PAGE_TYPES`` in
your ``.backlinks``. Leave it out and ``type:`` is left empty, so
``backlinks`` will ask for it later (see :doc:`types`).

The page bodies are plain files in ``src/mdpage/templates/``. Edit them to
change what new pages look like; ``{header}`` and ``{citation}`` are filled
in.

Search
------

.. code-block:: bash

   mdpage search Wiki luck skill

This prints a link for every page under ``Wiki`` whose title or tags contain
*all* the terms, ignoring case. A term can be in the title and another in the
tags. No matches: no output, and exit code 1.

Titles and tags come from the ``backlinks`` database, not the files, so a
search is fast however big the wiki is. The catch is that the database is
only as current as the last ``backlinks`` run (or commit, with the hook). A
page you just created or retitled won't show up until then.

To search the page text, ask for it:

``-b``
   Page text only. This reads the files, so it is always current and needs
   no database.
``-a``
   Title, tags and page text.
``-t``, ``-g``
   Title only, or tags only.

Flags combine: ``-t -b`` searches titles and text. The ``# Backlinks``
section is never searched, so a page doesn't match just because a matching
page links to it. The generated mind map page is skipped, since it names
every page.

The database is found the same way ``backlinks`` finds it: ``--db``, or
``SQLITE_DB_PATH`` in the nearest ``.backlinks``. Search opens it read-only.
If there's no database, it says so and stops rather than returning nothing.

Link
----

.. code-block:: bash

   $ mdpage link Wiki/SlipBox/luck_in_life.md
   [Luck in Life](/SlipBox/luck_in_life.md)

Paste the output into another page. The title comes from the page's front
matter, or its file name if it has none.

The wiki root
-------------

``search`` and ``link`` print paths from the wiki root, the same ``/`` that
``backlinks`` uses. They take it from ``--root``, or else from ``ROOT_DIR`` in
the nearest ``.backlinks``. With neither, ``search`` uses the folder you gave
it, and ``link`` stops with an error.

Reference
---------

.. literalinclude:: _generated/mdpage_help.txt
   :language: text
