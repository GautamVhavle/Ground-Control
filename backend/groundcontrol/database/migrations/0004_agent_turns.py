"""Migration 0004 - Add the ``agent_turns`` table for Voice Agent conversation memory.

Stores the question and spoken answer of every Voice Agent exchange so a conversation can
continue after a restart. Images are never stored.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import sqlite3

VERSION: int = 4
DESCRIPTION: str = "Add agent_turns for Voice Agent memory"


def up(conn: sqlite3.Connection) -> None:
    """Create ``agent_turns`` and its conversation index."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS agent_turns (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id  TEXT    NOT NULL,
            created_at       TEXT    NOT NULL,
            question         TEXT    NOT NULL,
            answer           TEXT    NOT NULL,
            interrupted      INTEGER NOT NULL DEFAULT 0,
            context_summary  TEXT,
            llm_model        TEXT,
            voice            TEXT,
            stt_ms           REAL,
            llm_ttft_ms      REAL,
            first_audio_ms   REAL,
            total_ms         REAL
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_agent_turns_conversation "
        "ON agent_turns (conversation_id, id)"
    )
