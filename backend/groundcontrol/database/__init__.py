"""SQLite database layer - schema, migrations, and repositories.

Exported symbols
----------------
DatabaseError
    Exception raised when a database operation fails.
MigrationError
    Exception raised when a migration cannot be applied.
TranscriptCreateData
    Data class holding the fields required to create a transcript record.
TranscriptRecord
    Data class representing a persisted transcript.
TranscriptFilters
    Optional filter parameters for listing/searching transcripts.
TranscriptPage
    Paginated slice of transcript records.
TranscriptRepository
    Protocol that all transcript repository implementations must satisfy.
DatabaseManager
    Manages the SQLite file path and connection lifecycle.
MigrationRunner
    Discovers and applies pending forward-only migrations.
SQLiteTranscriptRepository
    Production SQLite-backed :class:`TranscriptRepository`.
AgentTurn, AgentTurnCreate, AgentTurnRepository
    Voice Agent conversation memory records and their repository Protocol.
SQLiteAgentTurnRepository
    Production SQLite-backed :class:`AgentTurnRepository`.
get_database_manager
    Return (and lazily create) the process-wide :class:`DatabaseManager` singleton.
set_database_manager
    Replace the singleton - primarily used in tests.
"""

from __future__ import annotations

from groundcontrol.database._agent_repo import (
    AgentTurn,
    AgentTurnCreate,
    AgentTurnRepository,
    SQLiteAgentTurnRepository,
)
from groundcontrol.database._connection import DatabaseManager
from groundcontrol.database._migrations import MigrationRunner
from groundcontrol.database._transcript_repo import SQLiteTranscriptRepository
from groundcontrol.database._types import (
    DatabaseError,
    MigrationError,
    TranscriptCreateData,
    TranscriptFilters,
    TranscriptPage,
    TranscriptRecord,
    TranscriptRepository,
)

__all__ = [
    "AgentTurn",
    "AgentTurnCreate",
    "AgentTurnRepository",
    "DatabaseError",
    "DatabaseManager",
    "MigrationError",
    "MigrationRunner",
    "SQLiteAgentTurnRepository",
    "SQLiteTranscriptRepository",
    "TranscriptCreateData",
    "TranscriptFilters",
    "TranscriptPage",
    "TranscriptRecord",
    "TranscriptRepository",
    "get_database_manager",
    "set_database_manager",
]

_database_manager: DatabaseManager | None = None


def get_database_manager() -> DatabaseManager:
    """Return the process-wide :class:`DatabaseManager` singleton.

    On first call, constructs the manager pointed at the path returned by
    :func:`groundcontrol.system.paths.resolve_db_path` and ensures the parent
    directory exists.  Subsequent calls return the same instance.
    """
    global _database_manager
    if _database_manager is None:
        from groundcontrol.system.paths import resolve_db_path

        db_path = resolve_db_path()
        _database_manager = DatabaseManager(db_path)
        _database_manager.ensure_parent_dir()
    return _database_manager


def set_database_manager(manager: DatabaseManager | None) -> None:
    """Replace the process-wide :class:`DatabaseManager` singleton.

    Pass ``None`` to reset to the default lazy-initialised manager on the next
    :func:`get_database_manager` call.  Primarily used in tests.
    """
    global _database_manager
    _database_manager = manager
