"""SQLite connection management.

Provides :class:`DatabaseManager` which owns the path to the SQLite file and
exposes a context manager for acquiring a connection.  Each call to
:meth:`DatabaseManager.connect` opens a fresh connection for the calling thread
and closes it on exit, satisfying SQLite's thread-safety requirements.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import TYPE_CHECKING

from loguru import logger

from groundcontrol.database._types import DatabaseError

if TYPE_CHECKING:
    from collections.abc import Generator
    from pathlib import Path


class DatabaseManager:
    """Manages the lifecycle of the SQLite database file.

    Args:
        db_path: Absolute path to the SQLite database file.
            The parent directory must exist; the file is created on first connection.
    """

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path

    @property
    def db_path(self) -> Path:
        """Return the configured database file path."""
        return self._db_path

    @contextmanager
    def connect(self) -> Generator[sqlite3.Connection, None, None]:
        """Open a SQLite connection, yield it, then commit and close.

        The connection is configured with:
        - ``PRAGMA foreign_keys = ON`` - enforce referential integrity.
        - ``PRAGMA journal_mode = WAL`` - concurrent readers without blocking writers.
        - ``row_factory = sqlite3.Row`` - column access by name.

        On any exception inside the ``with`` block the transaction is rolled back
        and the exception is re-raised wrapped in :class:`DatabaseError`.
        """
        try:
            conn = sqlite3.connect(str(self._db_path), timeout=10.0)
        except sqlite3.Error as exc:
            msg = f"Failed to open database at {self._db_path}: {exc}"
            raise DatabaseError(msg) from exc

        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA journal_mode = WAL")
            yield conn
            conn.commit()
        except DatabaseError:
            conn.rollback()
            raise
        except sqlite3.Error as exc:
            conn.rollback()
            msg = f"Database error: {exc}"
            raise DatabaseError(msg) from exc
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @contextmanager
    def connect_raw(self) -> Generator[sqlite3.Connection, None, None]:
        """Like :meth:`connect` but does NOT auto-commit/rollback.

        Used by the migration runner which manages its own transaction boundaries
        per migration step.
        """
        try:
            conn = sqlite3.connect(str(self._db_path), timeout=10.0)
        except sqlite3.Error as exc:
            msg = f"Failed to open database at {self._db_path}: {exc}"
            raise DatabaseError(msg) from exc

        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA journal_mode = WAL")
            yield conn
        finally:
            conn.close()

    def ensure_parent_dir(self) -> None:
        """Create the parent directory for the database file if it does not exist."""
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        logger.debug("Database directory ensured", path=str(self._db_path.parent))
