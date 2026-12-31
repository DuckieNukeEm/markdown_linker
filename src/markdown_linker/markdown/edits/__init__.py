"""Edits to link text across the wiki: move, unlink, retitle, mentions.

These scan every page and write files, unlike the rest of ``markdown``,
which reads one page. Not imported by ``markdown/__init__`` (``titles``
needs ``book``, which needs ``markdown``).
"""
