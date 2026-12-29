"""Numbered forward-only database migrations for Ground Control.

Each migration is a Python module in this package named ``NNNN_description.py``
where ``NNNN`` is a zero-padded integer version number.  The :mod:`_migrations`
runner discovers all modules in this package, sorts them by version, and applies
any that have not yet been recorded in the ``_migrations`` tracking table.

Migration module contract
-------------------------
Every migration module must define:

``VERSION`` : int
    Unique monotonically-increasing version number (e.g. ``1``, ``2``, ``3``).
``DESCRIPTION`` : str
    Short human-readable description (used in log messages and the tracking table).
``up(conn: sqlite3.Connection) -> None``
    Function that applies this migration.  Called inside an active transaction;
    must not call ``commit()`` or ``rollback()``.
"""

from __future__ import annotations
