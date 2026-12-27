markdown_linker
===============

``backlinks`` reads a folder of markdown pages, finds the links between
them, and adds a ``# Backlinks`` section to every page that something links
to. It remembers what it has seen in a small SQLite database, so later runs
only touch what changed. It was built for `Wiki.js`_ wikis kept in git, but
any folder of markdown works.

Before a run, ``beta.md`` knows nothing about who links to it:

.. code-block:: markdown

   ---
   title: Beta
   tags: writing
   ---
   Short sentences.

``alpha.md`` contains ``[Beta](/beta.md)``. After a run, ``beta.md`` reads:

.. code-block:: markdown

   ---
   title: Beta
   tags: writing
   id: f12e07367c094d97974b9914f422cfe1
   backlink: true
   lock: false
   type: note
   ---
   Short sentences.

   # Backlinks

   - [Alpha](/alpha.md)

The ``id``, ``backlink``, ``lock`` and ``type`` lines are added once and then
left alone. :doc:`concepts` explains each of them.

.. toctree::
   :maxdepth: 2
   :caption: Using it

   quickstart
   concepts
   configuration
   types
   dry_run
   git_hook
   mind_map
   mdpage
   maintenance

.. toctree::
   :maxdepth: 2
   :caption: Working on it

   internals
   api

.. _Wiki.js: https://js.wiki
