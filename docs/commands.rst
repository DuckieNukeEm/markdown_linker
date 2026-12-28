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
   * - :ref:`markdown_linker [FILES] <cmd-run>`
     - Read pages, record their links, write ``# Backlinks`` sections.
   * - :ref:`markdown_linker --config / --del-config <cmd-config>`
     - Store or delete settings in the database, then exit.
   * - :ref:`markdown_linker --wikijs-snippet <cmd-snippet>`
     - Print the mind map viewer for Wiki.js, then exit.
   * - :ref:`markdown_linker report <cmd-report>`
     - List broken links, unlinked pages, case-twin tags, untyped pages.
   * - :ref:`markdown_linker move <cmd-move>`
     - Move a page and rewrite every link to it.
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

.. _cmd-run:

Run (no subcommand)
~~~~~~~~~~~~~~~~~~~

Process ``FILES``, or every page under the root when none are given.

.. code-block:: bash

   markdown_linker
   markdown_linker /notes/alpha.md --dry-run

Every option:

.. code-block:: bash

   markdown_linker /gamma.md --root w --db wiki.db --deleted /old.md \
       --types .md --no-change-only --tag-case lower \
       --mindmap-page-loc Mind_Map.md --default-type note --dry-run -q

``--validate-database`` and ``--ignore-type-check`` are left out above:
``--validate-database`` reads every page, so ``FILES`` would be ignored, and
``--ignore-type-check`` can't be used with ``--default-type``.

Full table: :doc:`running`.

.. literalinclude:: _generated/cmd_run.txt
   :language: text

.. _cmd-config:

--config and --del-config
~~~~~~~~~~~~~~~~~~~~~~~~~

Store settings in the database's ``config`` table, or delete them. Values
are parsed as YAML and checked first; a bad value stores nothing. No run
happens.

.. code-block:: bash

   markdown_linker --config TAG_CASE=lower DEFAULT_TYPE=note
   markdown_linker --del-config TAG_CASE DEFAULT_TYPE
   markdown_linker --db wiki.db --config TAG_CASE=lower --del-config DEFAULT_TYPE

Keys and types: :doc:`configuration`. Details: :ref:`running
<storing-settings>`.

.. _cmd-snippet:

--wikijs-snippet
~~~~~~~~~~~~~~~~

Print the HTML that draws the mind map, for Wiki.js **Head HTML**. Nothing
else is read or written.

.. code-block:: bash

   markdown_linker --wikijs-snippet > head.html

Details: :doc:`mind_map`.

.. _cmd-report:

report
~~~~~~

List what needs fixing. Reads the database only.

.. code-block:: bash

   markdown_linker report
   markdown_linker report --db .git/backlinks.db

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

.. _cmd-hook:

markdown_linker-hook
--------------------

Run from ``.git/hooks/pre-commit``. Processes the staged pages (deletes and
renames too) and stages the pages it rewrote. All other settings come from
``.markdown_linker`` or the database.

.. code-block:: bash

   printf '#!/bin/sh\nexec markdown_linker-hook -q\n' > .git/hooks/pre-commit
   chmod +x .git/hooks/pre-commit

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
``$VISUAL`` / ``$EDITOR``.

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

Print a link for every page under ``LOCATION`` that matches all the terms.
Default: titles and tags, from the database.

.. code-block:: bash

   mdpage search Wiki luck skill

Every option (``--json`` and ``--paths`` exclude each other):

.. code-block:: bash

   mdpage search Wiki luck -a -t -g -b --root Wiki --db wiki.db --json

Full table: :doc:`mdpage`.

.. literalinclude:: _generated/cmd_mdpage_search.txt
   :language: text

.. _cmd-mdpage-link:

mdpage link
~~~~~~~~~~~

Print a ready-to-paste link to one page.

.. code-block:: bash

   mdpage link Wiki/SlipBox/luck_in_life.md --root Wiki

Full table: :doc:`mdpage`.

.. literalinclude:: _generated/cmd_mdpage_link.txt
   :language: text
