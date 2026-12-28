Commands
========

Every command and subcommand on one page: what it does, a call with every
option, and its ``-h`` output. The ``-h`` blocks are generated from the code
on every docs build. The page linked under each command has the full option
table (type, default, meaning) and more examples.

.. list-table::
   :header-rows: 1
   :widths: 44 56

   * - Command
     - What it does
   * - :ref:`markdown_linker init <cmd-init>`
     - Write ``.markdown_linker``, install the hook, run once.
   * - :ref:`markdown_linker hook install <cmd-hook-install>`
     - Install the pre-commit hook, or the GitHub Action.
   * - :ref:`markdown_linker [run] [FILES] <cmd-run>`
     - Read pages, record their links, write ``# Backlinks`` sections.
   * - :ref:`markdown_linker config <cmd-config>`
     - ``get``, ``set``, ``unset``, ``show`` settings.
   * - :ref:`markdown_linker snippet <cmd-snippet>`
     - Print the mind map viewer for Wiki.js.
   * - :ref:`markdown_linker report <cmd-report>`
     - List broken links, unlinked pages, case-twin tags, untyped pages.
   * - :ref:`markdown_linker move <cmd-move>`
     - Move a page and rewrite every link to it.
   * - :ref:`markdown_linker delete <cmd-delete>`
     - Delete a page; list, or unlink, the links to it.
   * - :ref:`markdown_linker mentions <cmd-mentions>`
     - List (or link) other pages' titles written but not linked.
   * - :ref:`markdown_linker export <cmd-export>`
     - Write the mind map graph as json, dot, graphml or standalone html.
   * - :ref:`markdown_linker-hook <cmd-hook>`
     - Git pre-commit hook: run on the staged pages.
   * - :ref:`mdpage new <cmd-mdpage-new>`
     - Write a new page from a template.
   * - :ref:`mdpage search <cmd-mdpage-search>`
     - Find pages by title, tag or text.
   * - :ref:`mdpage link <cmd-mdpage-link>`
     - Print a markdown link to a page.

Exit codes for every ``markdown_linker`` command are in :ref:`running
<exit-codes>`.

markdown_linker
---------------

.. _cmd-init:

init
~~~~

Set up a wiki in one step: write ``.markdown_linker`` (at the top of the
git repository, else here), install the pre-commit hook, then run
``--validate-database``. It refuses to replace an existing
``.markdown_linker`` or someone else's hook without ``--force``.

.. code-block:: bash

   markdown_linker init

Every option:

.. code-block:: bash

   markdown_linker init --root wiki --db /srv/wiki.db --no-hook --no-run --force

Full table: :doc:`git_hook`.

.. literalinclude:: _generated/cmd_init.txt
   :language: text

.. _cmd-hook-install:

hook install
~~~~~~~~~~~~

Write the pre-commit hook (it runs this Python by absolute path), or with
``--github-action`` a workflow that rebuilds backlinks on every push, for
pages edited in the Wiki.js editor.

.. code-block:: bash

   markdown_linker hook install

Every option:

.. code-block:: bash

   markdown_linker hook install --github-action --force

Full table: :doc:`git_hook`.

.. literalinclude:: _generated/cmd_hook_cmd.txt
   :language: text

.. literalinclude:: _generated/cmd_hook_install.txt
   :language: text

.. _cmd-run:

run (or no subcommand)
~~~~~~~~~~~~~~~~~~~~~~

Process ``FILES``, or every page under the root when none are given.
``FILES`` and ``--deleted`` take file paths or wiki paths.

.. code-block:: bash

   markdown_linker
   markdown_linker run wiki/notes/alpha.md --dry-run
   markdown_linker /notes/alpha.md --dry-run

Every option:

.. code-block:: bash

   markdown_linker /gamma.md --root w --db wiki.db --deleted /old.md \
       --types .md --no-change-only --tag-case lower \
       --mindmap-page-loc Mind_Map.md --default-type note --type-check \
       --dry-run -q

``--validate-database`` is left out above: it reads every page, so
``FILES`` would be ignored.

Removed flags (``--config``, ``--del-config``, ``--wikijs-snippet``,
``--MINDMAP_PAGE_LOC``, ``--ignore-type-check``) exit with code 2 and name
their replacement. Full table and removed flags: :doc:`running`.

.. literalinclude:: _generated/cmd_run.txt
   :language: text

.. _cmd-config:

config
~~~~~~

Read or change settings. ``set`` and ``unset`` write the nearest
``.markdown_linker`` (creating one if there's none; it then needs
``SQLITE_DB_PATH``), or the database's ``config`` table with ``--in-db``.
Values are parsed as YAML and checked first; a bad value or unknown key
writes nothing. No run happens.

.. code-block:: bash

   markdown_linker config set TAG_CASE=lower DEFAULT_TYPE=note
   markdown_linker config unset TAG_CASE DEFAULT_TYPE
   markdown_linker config get PAGE_TYPES
   markdown_linker config show

Every option:

.. code-block:: bash

   markdown_linker config set --in-db --db wiki.db TAG_CASE=lower "EXTRA_PAGE_TYPES=[essay]"
   markdown_linker config unset --in-db --db wiki.db TAG_CASE EXTRA_PAGE_TYPES
   markdown_linker config get --db wiki.db TAG_CASE
   markdown_linker config show --db wiki.db

Keys, types and sample output: :doc:`configuration`.

.. literalinclude:: _generated/cmd_config.txt
   :language: text

.. literalinclude:: _generated/cmd_config_set.txt
   :language: text

.. literalinclude:: _generated/cmd_config_unset.txt
   :language: text

.. literalinclude:: _generated/cmd_config_get.txt
   :language: text

.. literalinclude:: _generated/cmd_config_show.txt
   :language: text

.. _cmd-snippet:

snippet
~~~~~~~

Print the HTML that draws the mind map, for Wiki.js **Head HTML**. Nothing
else is read or written; it needs no settings.

.. code-block:: bash

   markdown_linker snippet > head.html

Details: :doc:`mind_map`.

.. literalinclude:: _generated/cmd_snippet.txt
   :language: text

.. _cmd-report:

report
~~~~~~

List what needs fixing. Reads the database only, unless ``--refresh``
runs first. ``--fail-on`` exits 4 when a chosen check finds something (for
CI).

.. code-block:: bash

   markdown_linker report
   markdown_linker report --json --fail-on broken

Every option:

.. code-block:: bash

   markdown_linker report --db .git/backlinks.db --json --fail-on broken,case-tags --refresh

Full table and sample output: :doc:`maintenance`.

.. literalinclude:: _generated/cmd_report.txt
   :language: text

.. _cmd-move:

move
~~~~

Move a page (wiki path or file path) and rewrite every link to it. Each
link keeps its form: relative stays relative, a wikilink stays a wikilink.

.. code-block:: bash

   markdown_linker move /Recipes/cacio_e_pepe.md /Recipes/Pasta/cacio_e_pepe.md

Every option:

.. code-block:: bash

   markdown_linker move <FROM> <TO> \
       --root Wiki --db Wiki/backlinks.db --dry-run -q

Full table: :doc:`maintenance`.

.. literalinclude:: _generated/cmd_move.txt
   :language: text

.. _cmd-delete:

delete
~~~~~~

Delete a page (wiki path or file path). The links to it are listed and left
broken, or with ``--unlink`` turned into their text.

.. code-block:: bash

   markdown_linker delete /Books/How_To_Read_A_Book.md --dry-run

Every option:

.. code-block:: bash

   markdown_linker delete <PAGE> --unlink \
       --root Wiki --db Wiki/backlinks.db --dry-run -q

Full table: :doc:`maintenance`.

.. literalinclude:: _generated/cmd_delete.txt
   :language: text

.. _cmd-mentions:

mentions
~~~~~~~~

List other pages' titles written in a page's text but not linked; ``--fix``
links the first mention of each.

.. code-block:: bash

   markdown_linker mentions

Every option:

.. code-block:: bash

   markdown_linker mentions --fix --min-length 4 \
       --root Wiki --db Wiki/backlinks.db -q

Full table: :doc:`maintenance`.

.. literalinclude:: _generated/cmd_mentions.txt
   :language: text

.. _cmd-export:

export
~~~~~~

Write the mind map graph (pages, links, tags) to a file. Reads the database
only.

.. code-block:: bash

   markdown_linker export --format html -o mind_map.html

Every option:

.. code-block:: bash

   markdown_linker export --format graphml -o out/mind_map.graphml --db Wiki/backlinks.db

Full table: :doc:`mind_map` (Export).

.. literalinclude:: _generated/cmd_export.txt
   :language: text

.. _cmd-hook:

markdown_linker-hook
--------------------

Run from ``.git/hooks/pre-commit`` (installed by ``init`` or
``hook install``), or by the pre-commit framework through
``.pre-commit-hooks.yaml``. Processes the staged pages (deletes and renames
too) and stages the pages it rewrote. All other settings come from
``.markdown_linker`` or the database.

.. code-block:: bash

   markdown_linker hook install
   markdown_linker-hook -q          # what the hook runs; by hand, for a test

Full table: :doc:`git_hook`.

.. literalinclude:: _generated/cmd_hook.txt
   :language: text

mdpage
------

.. literalinclude:: _generated/cmd_mdpage.txt
   :language: text

.. _cmd-mdpage-new:

mdpage new
~~~~~~~~~~

Write a new page from a template, print its path, open it in
``$VISUAL`` / ``$EDITOR``. ``--type`` defaults to ``DEFAULT_TYPE``; your
own templates go in ``TEMPLATES_DIR``.

.. code-block:: bash

   mdpage new Wiki/SlipBox --title "Luck in Life" --tags writing luck --type note

Every option:

.. code-block:: bash

   mdpage new Wiki/SlipBox --title "Luck in Life" --tags writing luck \
       --type quote --citation APA --lock --no-backlink --force -N

Full table: :doc:`mdpage`.

.. literalinclude:: _generated/cmd_mdpage_new.txt
   :language: text

.. _cmd-mdpage-search:

mdpage search
~~~~~~~~~~~~~

Print a link for every page under ``LOCATION`` (default: the wiki root)
that matches all the terms. Default fields: titles and tags, from the
database.

.. code-block:: bash

   mdpage search luck skill
   mdpage search Wiki/SlipBox luck

Every option (``--json`` and ``--paths`` exclude each other):

.. code-block:: bash

   mdpage search Wiki luck -a -t -g -b --root Wiki --db wiki.db --json

Full table: :doc:`mdpage`.

.. literalinclude:: _generated/cmd_mdpage_search.txt
   :language: text

.. _cmd-mdpage-link:

mdpage link
~~~~~~~~~~~

Print a ready-to-paste link to one page, given as a file path or a wiki
path.

.. code-block:: bash

   mdpage link Wiki/SlipBox/luck_in_life.md --root Wiki
   mdpage link /SlipBox/luck_in_life.md --root Wiki

Full table: :doc:`mdpage`.

.. literalinclude:: _generated/cmd_mdpage_link.txt
   :language: text
