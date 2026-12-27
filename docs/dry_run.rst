Reading a dry run
=================

``--dry-run`` does the whole run on an in-memory copy of the database and
then throws it away. No page is written, and the database file is not
touched at all (not even created if it doesn't exist yet). What you get is
a report of what *would* have happened. It goes to standard output and shows even with ``-q``.

This is real output from a two-page wiki where ``alpha.md`` links to
``beta.md`` (ids shortened):

.. code-block:: text

   DRY RUN: no pages written, no database changes kept.

   Pages: 2 would change
     /alpha.md
       ~ front matter  adds backlink, id, lock, type
     /beta.md
       + backlink  [Alpha](/alpha.md)
       ~ front matter  adds backlink, id, lock, type

   Tables: 6 rows would change
     md_tracker
       insert  unique_id=7fbd...  file_path=/beta.md  title=Beta  tags=writing  type=note  links_nbr=0  backlinks_nbr=1
       insert  unique_id=e882...  file_path=/alpha.md  title=Alpha  tags=writing  type=note  links_nbr=1  backlinks_nbr=0
     linkage
       insert  source_id=7fbd...  source_to_target_link=/alpha.md  is_backlink=1  target_id=e882...  status=Valid  can_backlink=0
       insert  source_id=e882...  source_to_target_link=/beta.md  is_backlink=0  target_id=7fbd...  status=Valid  can_backlink=1
     page_tag
       insert  page_id=7fbd...  tag=writing
       insert  page_id=e882...  tag=writing

Pages
-----

``+ backlink``
   A line would be added to the page's ``# Backlinks`` section.
``- backlink``
   A line would be removed, because the linking page no longer links here or
   is gone.
``~ backlink``
   Same link, new title: the linking page was renamed.
``~ front matter adds ...``
   Missing keys would be added.
``~ front matter key "old" -> "new"``
   A value would change, usually a tag being recased.

Tables
------

``insert``, ``update`` and ``delete`` rows, grouped by table. An update shows
only the columns that change. Timestamps are left out, because every touched
row gets a new one and listing them would bury the real changes. The
``config`` table is left out for the same reason. :doc:`internals` explains
what each table holds.

If pages have no type and you didn't pass ``--default-type`` or
``--ignore-type-check``, the report also has a ``Pages without a type``
section listing them.

Ids differ between runs
-----------------------

A new page gets a fresh random id each time, so the ids in a dry run won't
match the ones the real run writes. Everything else will.
