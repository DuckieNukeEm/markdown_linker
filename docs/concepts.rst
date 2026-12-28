Pages, links and front matter
=============================

What ``markdown_linker`` reads in a page, and what it writes. The parsing is
in ``src/markdown_linker/markdown/markdown.py`` (``Page``) and
``src/markdown_linker/yaml/yaml.py`` (front matter).

Example
-------

``alpha.md`` before a run:

.. code-block:: markdown

   ---
   title: Alpha
   tags: writing, luck
   ---
   See [Beta](/notes/beta.md) and [the docs](https://example.com).

   ```
   [not a link](/ignored.md)
   ```

After a run with ``--default-type note``, every key the tool needs has been
added, and ``beta.md`` has a backlink to Alpha:

.. code-block:: markdown

   ---
   title: Alpha
   tags: writing, luck
   id: e88250b2c1a34f0c8f1e5c2f7a9d6b40
   backlink: true
   lock: false
   type: note
   date: 2026-12-27T17:00:56.397Z
   ---
   See [Beta](/notes/beta.md) and [the docs](https://example.com).
   ...

Words
-----

Page
   One ``.md`` file under ``ROOT_DIR`` (``.html`` too, if ``--types``
   includes it). Hidden folders are skipped.
Wiki path
   A page's path from the wiki root, starting with ``/``:
   ``/notes/beta.md``. Links, the database, ``FILES`` arguments and
   ``--deleted`` all use wiki paths.
Link
   Markdown's ``[text](target)``. A target with spaces is written
   ``[text](</a b.md>)``.
Backlink
   A line in page B's ``# Backlinks`` section, pointing at page A, because A
   links to B.

Links
-----

========================================  ==================================
Link in the page                          Result
========================================  ==================================
``[Beta](/notes/beta.md)``                link to ``/notes/beta.md``; Beta
                                          gets a backlink
``[Beta](/notes/beta.md#intro)``          same page; the ``#anchor`` is kept
                                          in the database
``[Beta](</notes/my beta.md>)``           link to ``/notes/my beta.md``
``[Docs](https://example.com)``           recorded, never a backlink
``[x](/missing.md)``                      recorded as broken; listed by
                                          ``markdown_linker report``
anything in a code block or inline code   ignored
========================================  ==================================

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
     - Link text in other pages' backlinks sections. Without it, the file
       name is used.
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
* **Deleting:** pass the old path with ``--deleted``, run with
  ``--validate-database``, or commit the deletion with the
  :doc:`git_hook`. The page's links and the backlinks it gave other pages
  are removed.

Python
------

.. code-block:: python

   from markdown_linker.markdown import Page

   page = Page.load("/notes/beta.md", "/srv/wiki")  # (path, ROOT_DIR)
   page.front_matter["title"]   # 'Beta'
   page.links                   # {target: link text} for links in the body
   page.backlinks               # {source path: title} from # Backlinks
