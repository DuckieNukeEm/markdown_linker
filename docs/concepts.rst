Pages, links and front matter
=============================

What ``markdown_linker`` reads in a page, and what it writes. The parsing is
in ``src/markdown_linker/markdown/page.py`` (``Page``),
``src/markdown_linker/markdown/links.py`` (finding links),
``src/markdown_linker/utils/paths.py`` (``resolve_link``) and
``src/markdown_linker/yaml/front_matter.py`` (front matter).

Example
-------

``wiki/alpha.md`` before a run:

.. code-block:: markdown

   ---
   title: Alpha
   tags: [intro, books]
   type: note
   ---
   Start here. See [Beta](/beta.md) and [Pride and Prejudice](</Books/pride and prejudice.md>).
   On weekends I bake Cookies.

After ``markdown_linker --root wiki --db wiki.db``, every key the tool needs
has been added, and Alpha has a backlink from Beta (``beta.md`` says
``Back to [[alpha]].``):

.. code-block:: markdown

   ---
   title: Alpha
   tags: [intro, books]
   type: note
   id: fc44bc810ae147069e87e946a599e359
   backlink: true
   lock: false
   date: 2026-12-28T18:25:06.875Z
   ---
   Start here. See [Beta](/beta.md) and [Pride and Prejudice](</Books/pride and prejudice.md>).
   On weekends I bake Cookies.

   # Backlinks

   - [Beta](/beta.md)

Words
-----

Page
   One ``.md`` file under ``ROOT_DIR`` (``.html`` too, if ``--types``
   includes it). Hidden folders are skipped.
Wiki path
   A page's path from the wiki root, starting with ``/``:
   ``/Food/Cake.md``. Links, the database, ``FILES`` arguments and
   ``--deleted`` all use wiki paths.
Link
   Markdown's ``[text](target)``, a ``[[wikilink]]``, or a reference link
   ``[text][label]``. All forms are listed under Links below.
Backlink
   A line in page B's ``# Backlinks`` section, pointing at page A, because A
   links to B.

Links
-----

Every form below is found, outside code. Each target is resolved to a wiki
path, which is what the database stores and what ``report`` lists. The
examples are written in ``/Food/Cookies.md``, with ``/Food/Cake.md`` on
disk.

.. list-table::
   :header-rows: 1
   :widths: 44 56

   * - Written
     - Resolves to
   * - ``[Cake](/Food/Cake.md)``
     - ``/Food/Cake.md``
   * - ``[Cake](/Food/Cake.md#icing)``
     - ``/Food/Cake.md#icing`` (the anchor is kept)
   * - ``[Cake](Cake.md)``, ``[Cake](./Cake.md)``
     - ``/Food/Cake.md``: relative to the linking page's folder
   * - ``[Cake](../Food/Cake.md)``
     - ``/Food/Cake.md``
   * - ``[Cake](/Food/Cake)``, ``[Cake](Cake)``
     - ``/Food/Cake.md``: ``.md`` is added when the file has it (Wiki.js
       leaves it off)
   * - ``[Cake](/en/Food/Cake)``
     - ``/Food/Cake.md``: a Wiki.js locale prefix (``/en``, ``/pt-br``)
       is dropped when the path only exists without it
   * - ``[Cake](Food/Cake.md)`` in ``/Cars/honda.md``
     - ``/Food/Cake.md``: a relative path that doesn't exist from the
       page's folder is tried from the root (older wikis wrote these)
   * - ``[Pride and Prejudice](</Books/pride and prejudice.md>)``
     - ``/Books/pride and prejudice.md``: angle brackets for a path with
       spaces
   * - ``[[cake]]``, ``[[Cake|text]]``, ``[[cake#icing]]``,
       ``[[Pride and Prejudice]]``
     - ``/Food/Cake.md``, or ``/Books/pride and prejudice.md``: a wikilink
       matches a file name without ``.md`` (case-insensitive), else a page
       ``title``. Two matches is ambiguous: the link stays broken and a
       warning names both.
   * - ``[[Food/Cake]]``, ``[[Cake.md]]``
     - a path from the root; any file by its full name
   * - ``[text][c]``, ``[c][]``, ``[c]`` with ``[c]: Cake.md`` anywhere
     - ``/Food/Cake.md``: reference links use their definition's target
       (labels ignore case). ``[c]`` with no definition is plain text.
   * - ``[Docs](https://example.com)``
     - recorded as is, never a backlink
   * - ``[Honda](/Cars/Honda.md)`` in ``/Cars/chevy.md``
     - recorded as written, as broken (the file is ``honda.md``); listed by
       ``markdown_linker report``

A run never changes the links in a page's text, with one exception:
``PROPAGATE_TITLES`` swaps link text that was exactly a page's old title for
its new one. The commands that rewrite links are ``move`` (keeping each
one's form: relative stays relative, no ``.md`` stays without, wikilinks get
the new file name), ``delete --unlink`` (each link becomes its text) and
``mentions --fix`` (a mention becomes a link). Backlinks sections always use
``[Title](/absolute/path.md)``, e.g. ``[Alpha](/alpha.md)``. ``[``, ``]``
and ``\`` in a title are escaped there (``[Cake \[draft\]](/Food/Cake.md)``), so the
line reads back as the same title.

The backlinks section
---------------------

If page A links to page B, B gets:

.. code-block:: markdown

   # Backlinks

   - [Alpha](/alpha.md)

Rules:

* It is the only part of a page's body the tool writes.
* It runs from the ``# Backlinks`` heading to the next top-level ``#``
  heading or the end of the file.
* Entries are sorted by the linking page's title, and use its current
  title.
* When the last link to a page goes away, the section goes too.
* A page with ``backlink: false`` never has one (an existing one is
  removed).

Front matter
------------

The YAML block between the ``---`` lines at the top of a page. Missing keys
are added; keys already there are written back exactly as you wrote them.

.. list-table::
   :header-rows: 1
   :widths: 14 18 18 50

   * - Key
     - Type
     - Added by the tool
     - Meaning
   * - ``title``
     - string
     - no
     - Link text in other pages' backlinks sections. Without it, the full
       wiki path is used: ``- [/Cars/honda.md](/Cars/honda.md)``.
   * - ``tags``
     - comma-separated string
     - no
     - Stored per page; drawn in the :doc:`mind_map`; recased by
       :ref:`TAG_CASE <cfg-tag-case>`.
   * - ``id``
     - 32 hex characters
     - yes, once
     - The database tracks pages by id, not path. Never change it. Two pages
       with the same id stop the run (exit 2); delete the ``id:`` line from
       the copy.
   * - ``backlink``
     - bool
     - yes, ``true``
     - ``false``: never give this page a backlinks section.
   * - ``lock``
     - bool
     - yes, ``false``
     - ``true``: never write this file. Its links still count. A locked page
       missing ``id``, ``backlink`` or ``lock`` is skipped with a warning.
   * - ``type``
     - one of ``PAGE_TYPES``
     - when a type is chosen
     - What kind of page it is. See :doc:`types`.
   * - ``date``
     - ISO time, UTC
     - set on every write
     - When the page was last saved. Wiki.js writes it too. Drives the date
       filter in the :doc:`mind_map`.

Other keys (``description``, ``published``, ``editor``, ``dateCreated``…)
are kept untouched. A page with no front matter at all gets a block with
the keys above.

A page whose front matter isn't valid YAML is skipped, with one warning
naming the file and a count at the end of the run. The usual cause is a
missing space after a colon: ``id:30a8...`` instead of ``id: 30a8...``.

Moving and deleting pages
-------------------------

* **Moving:** use ``markdown_linker move OLD NEW`` (:doc:`maintenance`). It
  rewrites links in other pages too. Moving the file by hand leaves those
  links pointing at the old path.
* **Deleting:** use ``markdown_linker delete PAGE`` (:doc:`maintenance`),
  which lists the links to it and, with ``--unlink``, turns them into
  plain text. A page deleted by hand: pass the old path with ``--deleted``,
  run with ``--validate-database``, or commit the deletion with the
  :doc:`git_hook`. Either way the page's links and the backlinks it gave
  other pages are removed; links to it in other pages stay, broken.

Python
------

.. code-block:: python

   from markdown_linker.markdown import Page

   page = Page.load("/beta.md", "wiki")  # (path, ROOT_DIR)
   page.front_matter["title"]   # 'Beta'
   page.links                   # {target: link text} for links in the body
   page.backlinks               # {source path: title} from # Backlinks
