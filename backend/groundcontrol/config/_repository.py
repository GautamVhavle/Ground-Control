"""SQLite-backed key-value repository for application settings."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pathlib import Path


class SettingsRepository:
    """Reads and writes settings sections to the SQLite Settings table.

    Each settings section (general, speech, llm, …) is stored as a single row
    where ``key`` is the section name and ``value`` is the JSON-encoded section dict.

    This class uses the stdlib ``sqlite3`` module synchronously so it can be called
    during bootstrap before the async event loop is running.
    """

    def __init__(self, db_path: Path) -> None:
        """Open the database at *db_path*, creating the Settings table if absent."""
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._db_path = db_path
        self._ensure_table()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._db_path)

    def _ensure_table(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS Settings (
                    key        TEXT PRIMARY KEY,
                    value      TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get(self, key: str) -> dict[str, Any] | None:
        """Return the JSON-decoded value for *key*, or ``None`` if absent."""
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM Settings WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        return json.loads(row[0])  # type: ignore[no-any-return]

    def set(self, key: str, value: dict[str, Any]) -> None:
        """Upsert *key* → JSON(*value*) into the Settings table."""
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO Settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value      = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (key, json.dumps(value), self._now()),
            )

    def get_all(self) -> dict[str, dict[str, Any]]:
        """Return all rows as a mapping of section name → decoded dict."""
        with self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM Settings").fetchall()
        return {key: json.loads(value) for key, value in rows}

    def set_all(self, data: dict[str, dict[str, Any]]) -> None:
        """Upsert all *data* entries in a single transaction."""
        now = self._now()
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO Settings (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value      = excluded.value,
                    updated_at = excluded.updated_at
                """,
                [(key, json.dumps(value), now) for key, value in data.items()],
            )

    def delete(self, key: str) -> None:
        """Remove a settings entry by key."""
        with self._connect() as conn:
            conn.execute("DELETE FROM Settings WHERE key = ?", (key,))
