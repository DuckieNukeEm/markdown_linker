markdown_linker
===============

``markdown_linker`` reads a folder of markdown pages, finds the links
between them, and adds a ``# Backlinks`` section to every page that
something links to. A small SQLite database remembers the links, so later
runs only touch what changed. It was built for `Wiki.js`_ wikis kept in git,
but any folder of markdown works. ``mdpage``, installed alongside, makes,
finds and links pages.

Before a run, ``beta.md`` knows nothing about who links to it:

.. code-block:: markdown

   ---
   title: Beta
   tags: writing
   ---
   Short sentences.

``alpha.md`` contains ``[Beta](/beta.md)``. After ``markdown_linker
--default-type note``, ``beta.md`` reads:

.. code-block:: markdown

   ---
   title: Beta
   tags: writing
   id: f9fa8d2ab79247928f660017b49afa8a
   backlink: true
   lock: false
   type: note
   date: 2026-12-27T17:00:56.397Z
   ---
   Short sentences.

   # Backlinks

   - [Alpha](/alpha.md)

Start here
----------

* :doc:`overview`: every command, every option, and which page defines
  it. Use it to find anything.
* :doc:`quickstart`: install and set up a wiki in six steps.
* :doc:`running`: the main command and all its flags.

Every reference page has the same shape: an example, one call using every
option, a table of each option's type, default and meaning, the rules, and
the Python entry point.

.. toctree::
   :maxdepth: 2
   :caption: Start

   overview
   quickstart
   commands

.. toctree::
   :maxdepth: 2
   :caption: Reference

   running
   configuration
   concepts
   types
   dry_run
   git_hook
   mind_map
   maintenance
   mdpage

.. toctree::
   :maxdepth: 2
   :caption: Working on it

   internals
   api

.. _Wiki.js: https://js.wiki
