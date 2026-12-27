The mind map
============

An interactive graph of your wiki inside Wiki.js: pages, the links between
them, and their tags.

It has two halves. The tool writes a page holding the graph as JSON. A
script you paste into Wiki.js once turns that JSON into a picture. The
script has to live in Wiki.js, because Wiki.js strips ``<script>`` tags from
page content.

1. Turn on the page
-------------------

Pick where it goes, relative to the wiki root:

.. code-block:: bash

   backlinks --config MINDMAP_PAGE_LOC=Mind_Map.md

You can put ``MINDMAP_PAGE_LOC: Mind_Map.md`` in ``.backlinks`` instead.

From then on every run rewrites that page when the graph changes, and the
hook stages it. Don't edit it; your changes would be overwritten. To stop,
remove the setting (``--del-config MINDMAP_PAGE_LOC``, or delete the line
from ``.backlinks``). The file stays until you delete it. It is locked, so
the tool won't rewrite it after that.

2. Install the viewer (once)
----------------------------

.. code-block:: bash

   backlinks --wikijs-snippet

Copy everything it prints. In Wiki.js go to **Administration → Theme → Code
Injection → Head HTML Injection**, paste it, and click **Apply**. Every
page gets the script, but it only acts on a page with the mind map JSON. Only
then does it load the graph library (vis-network 9.1.9, from jsDelivr).

When you upgrade the tool, paste the snippet again. The copy in Wiki.js
doesn't update itself.

Using it
--------

Three views, each with its own address:

``/Mind_Map#pages``
   Every page and tag. Arrows are links; dashed lines go to tags. The **Show
   tags** box hides tags (``#pages-notags``).
``/Mind_Map#tag-hubs``
   Tags as hubs, sized by how many pages carry them.
``/Mind_Map#tag-index``
   An alphabetical list of tags, each opening to its pages.

* **Search**: typing highlights every match. Enter shows only the matches.
  Esc, or the ``Filter: ... ✕`` chip, brings everything back.
* **Types**: the legend chips are coloured by page type. Click one to hide or
  show that type. **All types** resets.
* **Click** a node to focus on it and its neighbours. **Double-click** a page
  to open it.

Updated date
------------

The **Updated** row finds pages by when they were last saved: the ``date:``
Wiki.js writes into the front matter. Pick **after** or **before**, then drag
the slider (earliest page to today) or type a day in the date box.

* **Dim** fades pages outside the range and leaves the layout alone.
* **Hide** removes them and redraws. While dragging, Hide waits until you let
  go of the slider.
* **✕** turns the filter off. It's off until you first use the slider or the
  box.

"After" includes the day itself; "before" doesn't. A tag counts as in range
when any of its pages is. Pages with no ``date:`` are always out of range; the
row says how many there are.

A page ``backlinks`` rewrites (a new backlink, added ``id``/``type``) gets
the time of that run as its ``date:``, so it counts as just updated.

Dates are stored by ``backlinks``, so run ``backlinks --validate-database``
once after upgrading. Until then, pages show as "no date".

If the page shows raw JSON, the viewer didn't run. Either the snippet isn't
installed, or the browser couldn't load vis-network. The browser console
says which.
