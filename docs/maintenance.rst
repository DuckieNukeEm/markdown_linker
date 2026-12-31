Maintenance: report, move, delete and mentions
==============================================

Four subcommands for looking after a wiki. All of them find
``.markdown_linker`` and the database the same way a normal run does. The
code is in ``src/markdown_linker/commands/report.py``,
``src/markdown_linker/markdown/edits/move.py`` (move and delete),
``src/markdown_linker/markdown/edits/mentions.py`` and
``src/markdown_linker/commands/page_cli.py`` (the command lines of the last
three).

markdown_linker report
----------------------

List what needs fixing. It reads the database only and never changes it,
unless ``--refresh`` runs first.

.. code-block:: text

   $ markdown_linker report
   Broken links: 1
     /Cars/chevy.md -> /Cars/Honda.md
   Pages with no links in or out: 0
   Tags that differ only by case: 1
     baking: Baking, baking
   Untyped pages: 3
     /Cars/chevy.md
     /Cars/honda.md
     /beta.md

For scripts and CI, ``--json`` prints the same lists keyed by check, and
``--fail-on`` turns chosen checks into a failing exit code:

.. code-block:: text

   $ markdown_linker report --json --fail-on broken
   {"broken": ["/Cars/chevy.md -> /Cars/Honda.md"], "orphans": [], "case_tags": ["baking: Baking, baking"], "untyped": ["/Cars/chevy.md", "/Cars/honda.md", "/beta.md"]}
   ERROR markdown_linker.main: report --fail-on: broken found something
   $ echo $?
   4

Every option:

.. code-block:: bash

   markdown_linker report --db .git/markdown_linker.db --json --fail-on broken,case-tags --refresh

.. list-table::
   :header-rows: 1
   :widths: 20 16 24 40

   * - Option
     - Type
     - Default
     - Meaning
   * - ``--db``
     - path
     - ``SQLITE_DB_PATH`` from ``.markdown_linker``
     - The database to read. If it doesn't exist, that's an error (exit 1,
       "run markdown_linker first"), and nothing is created.
   * - ``--json``
     - flag
     - off
     - Print one JSON object instead of the text:
       ``{"broken": [...], "orphans": [...], "case_tags": [...],
       "untyped": [...]}``. Each list holds the same strings as the text
       report.
   * - ``--fail-on``
     - one or more of ``broken``, ``orphans``, ``case-tags``, ``untyped``
       (space- or comma-separated; may repeat)
     - none
     - Exit 4 if any chosen check lists anything. The report still prints,
       and an ERROR line on stderr names the checks. An unknown name is a
       usage error (exit 2).
   * - ``--refresh``
     - flag
     - off
     - Run first: a normal ``markdown_linker`` run with your settings (and
       ``--db``), quiet. If that run fails, its exit code is returned and
       no report prints.
   * - ``-h``, ``--help``
     - flag
     -
     - Print the help, then exit.

The four checks:

Broken links
   Links that resolve to no file (every form in :doc:`concepts`). Shown
   as ``page -> link``, the link as written.
Pages with no links in or out
   Pages with no links of their own that no other page links to.
Tags that differ only by case
   Shown as ``lowercase: variant, variant``. Fix with ``TAG_CASE`` (see
   :doc:`configuration`).
Untyped pages
   Pages with no ``type:``. See :doc:`types`.

Exit codes: 0 (the report printed, even if it lists problems, without
``--fail-on``), 1 (no database path, or the database doesn't exist), 2 (a
bad ``--fail-on`` name), 4 (a ``--fail-on`` check found something). With
``--refresh``, a failed run's code (1, 2 or 3).

The generated mind map page is left out of all four. The results are only as
fresh as the last ``markdown_linker`` run. Python entry points:
``markdown_linker.commands.report.report(db_path)`` returns ``[(key, title,
[items])]``; ``render()`` formats it as text, ``as_json()`` as JSON, and
``failing(sections, keys)`` lists the keys that found something.

markdown_linker move
--------------------

Move a page and rewrite every link to it in other pages.

.. code-block:: text

   $ markdown_linker move /Food/Cake.md /Food/Desserts/Cake.md
   moved /Food/Cake.md -> /Food/Desserts/Cake.md; rewrote 1 link(s) in 1 page(s)

``/Food/Cookies.md`` had ``[Cake](Cake.md)``; it now has
``[Cake](Desserts/Cake.md)``, still relative.

Every option:

.. code-block:: text

   $ markdown_linker move /Food/Cake.md /Food/Desserts/Cake.md \
         --root wiki --db wiki.db --dry-run -q
   would move /Food/Cake.md -> /Food/Desserts/Cake.md; would rewrite 1 link(s) in 1 page(s)
     /Food/Cookies.md: 1 link(s)

.. list-table::
   :header-rows: 1
   :widths: 20 16 24 40

   * - Option
     - Type
     - Default
     - Meaning
   * - ``OLD``
     - path (required)
     -
     - The page to move. Either a wiki path (``/Food/Cake.md``) or a file
       path (``wiki/Food/Cake.md``) that
       exists under the wiki root.
   * - ``NEW``
     - ``.md`` path (required)
     -
     - Where to move it. Must not exist yet. Missing folders are created.
   * - ``--root``
     - path
     - ``ROOT_DIR``
     - The wiki root.
   * - ``--db``
     - path
     - ``SQLITE_DB_PATH``
     - The database to update afterwards.
   * - ``--dry-run``
     - flag
     - off
     - List the pages and link counts that would change. Change nothing.
   * - ``-q``, ``--quiet``
     - flag
     - off
     - Only print warnings and errors (the result line still prints).
   * - ``-h``, ``--help``
     - flag
     -
     - Print the help, then exit.

What it does, in order:

1. It checks everything first: OLD exists, NEW doesn't, and NEW ends in
   ``.md``. An error (exit 1) changes nothing.
2. It scans every page under the root. It doesn't rely on the database,
   which may be stale. Every link that resolves to OLD (any form in
   :doc:`concepts`) is rewritten to NEW, in the form it was written:

   * ``/Food/Cake.md`` stays absolute; ``Cake.md`` or ``../Food/Cake.md``
     stays relative to its page
   * no ``.md`` stays without; a Wiki.js ``/en`` prefix is kept
   * ``[[Cake]]`` gets the new file name; ``[[Food/Cake]]`` the new path;
     a path is also used when the new name alone would be ambiguous
   * ``[[Title]]`` links that matched a page title are left alone (a move
     doesn't change the title)
   * for ``[text][ref]`` links, the ``[ref]: target`` definition is
     rewritten
   * ``#anchor`` and ``?query`` are kept; a target with spaces becomes
     ``<...>``
   * links inside code, and in backlinks sections (step 5 rewrites
     those), are left alone
   * generated pages (the mind map, tag pages) are not scanned
3. Locked pages, and pages whose front matter can't be read, are not
   written. A warning names each one, because it still links to the old
   path.
4. It moves the file.
5. It runs ``markdown_linker`` on the new page and every page that linked to it,
   with the old path marked as deleted. That's the same thing the git hook
   does for a rename. Backlinks sections and the database end up under the
   new path.

Exit codes: 0 (moved, or the dry run printed), 1 (a check in step 1
failed, or a settings error), 2 (bad arguments, or two pages share an
``id``: checked before any file changes). The follow-up run in step 5
never prompts for types.

Python entry points: ``markdown_linker.markdown.edits.move.plan_move(root, old, new,
skip=())`` returns ``(rewrites, locked)`` and changes nothing; ``skip`` is
wiki paths (pages or folders) not to scan. ``apply_move(root, old, new,
rewrites)`` writes the pages and moves the file.

markdown_linker delete
----------------------

Delete a page, and list the links to it. With ``--unlink`` each link
becomes its text instead of being left broken.

.. code-block:: text

   $ markdown_linker delete /Cars/chevy.md --dry-run
   would delete /Cars/chevy.md; 1 link(s) in 1 page(s) point at it
     /Cars/honda.md: 1 link(s)
   $ markdown_linker delete /Cars/chevy.md --unlink -q
   deleted /Cars/chevy.md; unlinked 1 link(s) in 1 page(s)

``/Cars/honda.md`` had ``Compare [Chevy](chevy.md).``; it now reads
``Compare Chevy.``

Every option:

.. code-block:: bash

   markdown_linker delete /Cars/chevy.md --unlink --root wiki --db wiki.db --dry-run -q

.. list-table::
   :header-rows: 1
   :widths: 20 16 24 40

   * - Option
     - Type
     - Default
     - Meaning
   * - ``PAGE``
     - path (required)
     -
     - The page to delete: a wiki path (``/Cars/chevy.md``) or a file path
       (``wiki/Cars/chevy.md``) that
       exists under the wiki root.
   * - ``--unlink``
     - flag
     - off
     - In every page that links to PAGE, turn each link into the text it
       shows. Without it, those links are left in place, broken, and the
       result line says how many.
   * - ``--root``
     - path
     - ``ROOT_DIR``
     - The wiki root.
   * - ``--db``
     - path
     - ``SQLITE_DB_PATH``
     - The database to update afterwards.
   * - ``--dry-run``
     - flag
     - off
     - List each page that links to PAGE with its link count (locked pages
       marked ``(locked)``). Change nothing.
   * - ``-q``, ``--quiet``
     - flag
     - off
     - Only print warnings and errors (the result line still prints).
   * - ``-h``, ``--help``
     - flag
     -
     - Print the help, then exit.

What ``--unlink`` writes, for a link to the deleted page:

====================================  ======================
Before                                After
====================================  ======================
``[Chevy](/Cars/chevy.md)``           ``Chevy``
``![pic](/Cars/chevy.md)``            ``pic``
``[[chevy]]`` / ``[[chevy|Bowtie]]``  ``chevy`` / ``Bowtie``
``[the chevy][r]``                    ``the chevy``
``[r]: /Cars/chevy.md`` (definition)  line removed
====================================  ======================

Links in code and in backlinks sections are left alone; locked pages, and
pages whose front matter can't be read, are not written, and a warning names
each one. Links are counted as links: a definition isn't one. Then the file
is deleted and ``markdown_linker`` runs on the pages that linked to it, with
PAGE marked as deleted, so backlinks to and from it go away. The run never
prompts for types.

Exit codes: 0 (deleted, or the dry run printed), 1 (PAGE doesn't exist, or
a settings error), 2 (bad arguments, or two pages share an ``id``; nothing
is changed).

Python entry points: ``markdown_linker.markdown.edits.move.plan_delete(root, page,
skip=())`` returns an ``EditPlan`` (``rewrites``, ``locked``; each a
``Rewrite(path, text, links)`` with the unlinked text) and changes nothing.
``apply_delete(root, page, rewrites)`` writes the pages and deletes the
file. ``edit_links(text, target, root, page_path, index, edit)`` is the
loop move, delete and title propagation share: it applies ``edit`` to every
link that resolves to ``target``.

markdown_linker mentions
------------------------

List places where a page writes another page's title without linking it.
``--fix`` links them.

.. code-block:: text

   $ markdown_linker mentions
   /alpha.md: "Cookies" line 11
   $ markdown_linker mentions --fix -q
   /alpha.md: "Cookies" line 11
   linked 1 mention(s) in 1 page(s)

``/alpha.md`` had ``On weekends I bake Cookies.``; it now reads ``On weekends
I bake [Cookies](/Food/Cookies.md).``

Every option:

.. code-block:: bash

   markdown_linker mentions --fix --min-length 4 --root wiki --db wiki.db -q

.. list-table::
   :header-rows: 1
   :widths: 20 16 24 40

   * - Option
     - Type
     - Default
     - Meaning
   * - ``--fix``
     - flag
     - off
     - Link the listed mentions: the words stay as written and become
       ``[words](/Food/Cookies.md)``. Then ``markdown_linker`` runs on the
       changed pages. Locked pages are listed but not written.
   * - ``--min-length``
     - integer
     - ``4``
     - Ignore titles shorter than this many characters, so short titles
       don't match everywhere (``--min-length 5`` skips "Beta" and "Cake").
   * - ``--root``
     - path
     - ``ROOT_DIR``
     - The wiki root.
   * - ``--db``
     - path
     - ``SQLITE_DB_PATH``
     - The database ``--fix``'s run updates.
   * - ``-q``, ``--quiet``
     - flag
     - off
     - Only print warnings and errors (the list still prints).
   * - ``-h``, ``--help``
     - flag
     -
     - Print the help, then exit.

How a mention is found:

* Titles come from every page's front matter, read from the files. A title
  that two pages share (ignoring case) is skipped: there's no telling which
  page is meant. Generated pages are not read.
* Only body text is searched: not the front matter, code, existing links,
  headings, or the backlinks section.
* A title matches whole words, ignoring case: "Cake" matches "cake" but not
  "Cakes". Where titles overlap, the longest wins.
* A page's own title, and pages it already links to, are skipped.
* Each page lists the first mention of each title only, with its line in
  the file (front matter counted). ``--fix`` links that one.

Exit codes: 0 (listed, or fixed), 1 (a settings error), 2 (bad arguments,
or two pages share an ``id``; nothing is changed).

Python entry points: ``markdown_linker.markdown.edits.mentions.find_mentions(root,
min_length=4, skip=())`` returns ``Mention(page, title, target, line, start,
end)`` items; ``fix_mentions(root, mentions)`` returns the ``Rewrite`` for
each page, without writing.
