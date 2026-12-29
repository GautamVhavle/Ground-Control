"""Migration 0003 - Add ``transcripts.stt_latency_ms``.

Stores the speech-to-text stage latency separately from the end-to-end
``latency_ms``. Rows created before this migration keep ``NULL``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import sqlite3

VERSION: int = 3
DESCRIPTION: str = "Add transcripts.stt_latency_ms"


def up(conn: sqlite3.Connection) -> None:
    """Add the nullable ``stt_latency_ms`` column unless it already exists."""
    # SQLite has no ADD COLUMN IF NOT EXISTS, so inspect the table first.
    columns = {row[1] for row in conn.execute("PRAGMA table_info(transcripts)")}
    if "stt_latency_ms" not in columns:
        conn.execute("ALTER TABLE transcripts ADD COLUMN stt_latency_ms REAL")
