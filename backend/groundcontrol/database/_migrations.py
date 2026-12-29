"""Migration runner for the Ground Control SQLite database.

Discovers all migration modules in the :mod:`groundcontrol.database.migrations`
package, determines which have not yet been applied, and executes them in order.

Features
--------
- Forward-only numbered migrations.
- Each migration is wrapped in its own ``BEGIN`` / ``COMMIT`` transaction;
  any error triggers ``ROLLBACK`` and raises :class:`MigrationError`.
- Database backed up to ``{db_path}.backup`` before the first migration in a batch.
- Dry-run mode validates all pending migrations without writing any changes.
- Schema validation on startup verifies that all expected tables exist.

Exported symbols
----------------
MigrationRunner
    Main class - instantiate with a :class:`DatabaseManager` and call
    :meth:`MigrationRunner.run`.
"""

from __future__ import annotations

import contextlib
import importlib
import pkgutil
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from loguru import logger

from groundcontrol.database._types import MigrationError

if TYPE_CHECKING:
    import sqlite3
    from types import ModuleType

    from groundcontrol.database._connection import DatabaseManager

# Tables that must exist after a fully-applied schema (used for validation).
_REQUIRED_TABLES: frozenset[str] = frozenset(
    {
        "_migrations",
        "settings",
        "speech_models",
        "llm_models",
        "transcripts",
        "downloads",
        "favorites",
        "recent_searches",
        "benchmarks",
    }
)


@dataclass(frozen=True)
class _Migration:
    """Metadata and callable for a single migration step."""

    version: int
    description: str
    module: ModuleType


def _discover_migrations() -> list[_Migration]:
    """Return all migration modules sorted by version number.

    Uses ``pkgutil.iter_modules`` for normal installs and falls back to a
    hard-coded registry when running inside a frozen PyInstaller bundle
    (where ``pkgutil`` cannot discover sub-modules).
    """
    import groundcontrol.database.migrations as _pkg

    migrations: list[_Migration] = []

    # Collect candidate module names from pkgutil (works in normal Python).
    module_names: list[str] = []
    with contextlib.suppress(Exception):
        for info in pkgutil.iter_modules(_pkg.__path__):
            if not info.name.startswith("_"):
                module_names.append(info.name)

    # Frozen fallback: pkgutil may find nothing inside a PyInstaller bundle.
    # Maintain a registry of known migration modules here.
    _KNOWN_MIGRATIONS = [  # noqa: N806
        "0001_initial",
        "0002_drop_logs_table",
        "0003_transcript_stt_latency",
        "0004_agent_turns",
    ]
    for name in _KNOWN_MIGRATIONS:
        if name not in module_names:
            module_names.append(name)

    for name in module_names:
        try:
            mod = importlib.import_module(f"groundcontrol.database.migrations.{name}")
        except ImportError:
            logger.warning("Could not import migration module", module=name)
            continue
        version: int | None = getattr(mod, "VERSION", None)
        description: str = getattr(mod, "DESCRIPTION", name)
        if not isinstance(version, int) or not callable(getattr(mod, "up", None)):
            logger.warning(
                "Skipping invalid migration module",
                module=name,
                reason="Missing VERSION or up() callable",
            )
            continue
        migrations.append(_Migration(version=version, description=description, module=mod))

    migrations.sort(key=lambda m: m.version)
    return migrations


def _ensure_migrations_table(conn: sqlite3.Connection) -> None:
    """Create the ``_migrations`` tracking table if it does not exist."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS _migrations (
            version     INTEGER PRIMARY KEY,
            applied_at  TEXT    NOT NULL,
            description TEXT    NOT NULL
        )
        """
    )
    conn.commit()


def _applied_versions(conn: sqlite3.Connection) -> set[int]:
    """Return the set of already-applied migration version numbers."""
    rows = conn.execute("SELECT version FROM _migrations").fetchall()
    return {row[0] for row in rows}


def _backup_database(db_path: Path) -> None:
    """Copy the database file to ``{db_path}.backup`` before the migration batch."""
    backup_path = Path(str(db_path) + ".backup")
    if db_path.exists():
        shutil.copy2(str(db_path), str(backup_path))
        logger.info("Database backed up before migration", backup=str(backup_path))
    else:
        logger.debug("Database file does not yet exist - skipping backup")


def _validate_schema(conn: sqlite3.Connection) -> None:
    """Verify that all required tables exist in the database.

    Comparison is case-insensitive so that databases created by older schema
    versions (where table names may have been capitalised) continue to pass.

    Raises :class:`MigrationError` if any table is missing.
    """
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    # Normalise to lowercase for comparison.
    present = {row[0].lower() for row in rows}
    missing = _REQUIRED_TABLES - present
    if missing:
        msg = f"Schema validation failed - missing tables: {sorted(missing)}"
        raise MigrationError(msg)
    logger.debug("Schema validation passed", tables=sorted(present & _REQUIRED_TABLES))


class MigrationRunner:
    """Discovers and applies pending database migrations.

    Args:
        manager: The :class:`DatabaseManager` whose database to migrate.
    """

    def __init__(self, manager: DatabaseManager) -> None:
        self._manager = manager

    def run(self, *, dry_run: bool = False) -> int:
        """Discover and apply all pending migrations.

        Args:
            dry_run: When ``True``, validates and logs pending migrations but
                does not write any changes to the database.

        Returns:
            The number of migrations applied (or that *would* be applied in dry-run mode).

        Raises:
            MigrationError: If any migration fails or schema validation fails after migration.
        """
        all_migrations = _discover_migrations()
        if not all_migrations:
            logger.debug("No migration modules found")
            return 0

        self._manager.ensure_parent_dir()

        with self._manager.connect_raw() as conn:
            _ensure_migrations_table(conn)
            applied = _applied_versions(conn)

        pending = [m for m in all_migrations if m.version not in applied]

        if not pending:
            logger.debug(
                "Database schema is up to date", version=max(m.version for m in all_migrations)
            )
            with self._manager.connect_raw() as conn:
                _validate_schema(conn)
            return 0

        logger.info(
            "Pending migrations",
            count=len(pending),
            versions=[m.version for m in pending],
            dry_run=dry_run,
        )

        if dry_run:
            for migration in pending:
                logger.info(
                    "[dry-run] Would apply migration",
                    version=migration.version,
                    description=migration.description,
                )
            return len(pending)

        # Back up before the first write.
        _backup_database(self._manager.db_path)

        applied_count = 0
        for migration in pending:
            self._apply_one(migration)
            applied_count += 1

        # Validate the full schema after all migrations.
        with self._manager.connect_raw() as conn:
            _validate_schema(conn)

        logger.info("Database migrations complete", applied=applied_count)
        return applied_count

    def _apply_one(self, migration: _Migration) -> None:
        """Apply a single migration inside its own transaction."""
        logger.info(
            "Applying migration",
            version=migration.version,
            description=migration.description,
        )
        with self._manager.connect_raw() as conn:
            try:
                conn.execute("BEGIN")
                migration.module.up(conn)
                conn.execute(
                    "INSERT INTO _migrations (version, applied_at, description) VALUES (?, ?, ?)",
                    (
                        migration.version,
                        datetime.now(UTC).isoformat(),
                        migration.description,
                    ),
                )
                conn.execute("COMMIT")
                logger.info(
                    "Migration applied",
                    version=migration.version,
                    description=migration.description,
                )
            except Exception as exc:
                with contextlib.suppress(Exception):
                    conn.execute("ROLLBACK")
                msg = f"Migration {migration.version} ({migration.description}) failed: {exc}"
                raise MigrationError(msg) from exc
