The git hook
============

The hook runs the tool on every commit, so backlinks land in the same commit
as the change that caused them. You stop running it by hand.

Install
-------

In the wiki's git repository:

.. code-block:: bash

   printf '#!/bin/sh\nexec backlinks-hook\n' > .git/hooks/pre-commit
   chmod +x .git/hooks/pre-commit

The hook finds settings the usual way, so put ``.backlinks`` in the
repository root. Seed the database once before the first commit:

.. code-block:: bash

   backlinks --validate-database

What happens on commit
----------------------

1. It looks at the staged files. A deleted page counts as deleted. A renamed
   page counts as the old path deleted and the new path changed.
2. It does a dry run first. If a page it would rewrite has unstaged edits,
   it stops and asks you to stage or stash them. That stops it from
   committing half your work by accident.
3. It runs for real and stages every page it rewrote.

Why a commit gets blocked
-------------------------

======  =====================================================================
Exit    Cause
======  =====================================================================
1       A bad setting, or a page it needs to rewrite has unstaged edits.
2       Two pages share an ``id``.
3       A staged page has no ``type:``. The hook can't ask, so it stops. Fix
        the pages, or set ``DEFAULT_TYPE`` or ``IGNORE_TYPE_CHECK`` in
        ``.backlinks``. See :doc:`types`.
======  =====================================================================

Each case prints the reason. Nothing is written or staged when the hook
stops.

To commit once without the hook:

.. code-block:: bash

   git commit --no-verify
