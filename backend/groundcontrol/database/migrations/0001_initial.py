"""Migration 0001 - Initial schema.

Creates all core tables and indexes defined in DATABASE.md.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import sqlite3

VERSION: int = 1
DESCRIPTION: str = "Initial schema"


def up(conn: sqlite3.Connection) -> None:
    """Apply the initial schema."""
    # Each statement is issued via execute() rather than executescript() so that
    # the BEGIN transaction opened by MigrationRunner._apply_one() remains active.
    # executescript() auto-commits any open transaction before running, which
    # would break the atomicity guarantee (version INSERT + DDL in one unit).
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS _migrations (
            version     INTEGER PRIMARY KEY,
            applied_at  TEXT    NOT NULL,
            description TEXT    NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS settings (
            key        TEXT PRIMARY KEY,
            value      TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS speech_models (
            id              TEXT    PRIMARY KEY,
            name            TEXT    NOT NULL,
            engine          TEXT    NOT NULL,
            size            TEXT    NOT NULL,
            path            TEXT    NOT NULL,
            language        TEXT,
            downloaded_at   TEXT    NOT NULL,
            file_size_bytes INTEGER NOT NULL,
            metadata        TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS llm_models (
            id              TEXT    PRIMARY KEY,
            name            TEXT    NOT NULL,
            provider        TEXT    NOT NULL,
            path            TEXT,
            parameters      TEXT,
            downloaded_at   TEXT,
            file_size_bytes INTEGER,
            metadata        TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS transcripts (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at        TEXT    NOT NULL,
            language          TEXT,
            speech_model      TEXT    NOT NULL,
            llm_model         TEXT,
            raw_text          TEXT    NOT NULL,
            corrected_text    TEXT,
            latency_ms        REAL    NOT NULL,
            audio_duration_ms REAL    NOT NULL,
            device            TEXT    NOT NULL,
            favorite          INTEGER NOT NULL DEFAULT 0,
            tags              TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS downloads (
            id               TEXT PRIMARY KEY,
            model_id         TEXT NOT NULL,
            url              TEXT NOT NULL,
            status           TEXT NOT NULL,
            progress         REAL NOT NULL DEFAULT 0,
            total_bytes      INTEGER,
            downloaded_bytes INTEGER NOT NULL DEFAULT 0,
            started_at       TEXT    NOT NULL,
            completed_at     TEXT,
            error            TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS logs (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT    NOT NULL,
            level     TEXT    NOT NULL,
            module    TEXT    NOT NULL,
            message   TEXT    NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS favorites (
            transcript_id INTEGER PRIMARY KEY,
            created_at    TEXT    NOT NULL,
            FOREIGN KEY (transcript_id) REFERENCES transcripts(id) ON DELETE CASCADE
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS recent_searches (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            query       TEXT    NOT NULL,
            searched_at TEXT    NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS benchmarks (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            model_id    TEXT NOT NULL,
            model_type  TEXT NOT NULL,
            metric      TEXT NOT NULL,
            value       REAL NOT NULL,
            unit        TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            metadata    TEXT
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_transcripts_created_at ON transcripts(created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_transcripts_language ON transcripts(language)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_downloads_status ON downloads(status)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_benchmarks_model ON benchmarks(model_id, model_type)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_transcripts_favorite "
        "ON transcripts(favorite) WHERE favorite = 1"
    )
