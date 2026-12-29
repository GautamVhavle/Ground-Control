"""Migration 0002 - Drop the unused ``logs`` table.

Application logs are written to rotating files only; nothing reads this table.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import sqlite3

VERSION: int = 2
DESCRIPTION: str = "Drop unused logs table"


def up(conn: sqlite3.Connection) -> None:
    """Drop the ``logs`` table and its timestamp index if present."""
    # Dropping the table removes its indexes too; the explicit drop covers
    # the index created by the former SQLite log sink.
    conn.execute("DROP INDEX IF EXISTS idx_logs_timestamp")
    conn.execute("DROP TABLE IF EXISTS logs")
