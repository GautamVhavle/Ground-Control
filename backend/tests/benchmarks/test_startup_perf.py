"""Performance benchmarks for application startup.

Targets:
  - Module import time (groundcontrol package):     < 2 s cold, < 0.5 s warm
  - Settings load from SQLite:                   < 5 ms
  - DatabaseManager initialisation + migrations: < 100 ms

These tests measure the Python-layer startup costs only.  The Tauri shell
startup (Rust binary load, WebView initialisation) is not measured here.
"""

from __future__ import annotations

import importlib
import time
from typing import TYPE_CHECKING

import pytest

from groundcontrol.database import DatabaseManager, MigrationRunner

if TYPE_CHECKING:
    from pathlib import Path

# ---------------------------------------------------------------------------
# Module import benchmark
# ---------------------------------------------------------------------------


@pytest.mark.benchmark
def test_groundcontrol_import_warm() -> None:
    """Re-importing the already-loaded groundcontrol package must complete in < 500 ms.

    The module is already in sys.modules when the test suite runs, so this
    measures the warm-import path (cache hit).
    """
    # Ensure the package is loaded
    import groundcontrol  # noqa: F401  # type: ignore[import-untyped]

    start = time.perf_counter()
    importlib.import_module("groundcontrol")
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert elapsed_ms < 500.0, f"Warm import took {elapsed_ms:.2f} ms - target < 500 ms"


@pytest.mark.benchmark
def test_config_settings_load() -> None:
    """Constructing a default Settings object must complete in < 5 ms."""
    from groundcontrol.config.settings import Settings

    start = time.perf_counter()
    settings = Settings()
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert settings is not None
    assert elapsed_ms < 5.0, f"Settings() construction took {elapsed_ms:.2f} ms - target < 5 ms"


@pytest.mark.benchmark
def test_database_manager_init(tmp_path: Path) -> None:
    """Constructing a DatabaseManager must complete in < 10 ms."""
    db_path = tmp_path / "startup_bench.db"

    start = time.perf_counter()
    manager = DatabaseManager(db_path)
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert manager is not None
    assert elapsed_ms < 10.0, f"DatabaseManager() took {elapsed_ms:.2f} ms - target < 10 ms"


@pytest.mark.benchmark
def test_migration_runner_on_fresh_db(tmp_path: Path) -> None:
    """Applying all migrations to a fresh database must complete in < 100 ms."""
    db_path = tmp_path / "migration_bench.db"
    manager = DatabaseManager(db_path)
    manager.ensure_parent_dir()
    runner = MigrationRunner(manager)

    start = time.perf_counter()
    runner.run()
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert elapsed_ms < 100.0, f"MigrationRunner.run() took {elapsed_ms:.2f} ms - target < 100 ms"


@pytest.mark.benchmark
def test_migration_runner_idempotent_is_fast(tmp_path: Path) -> None:
    """Re-running migrations on an already-migrated DB must complete in < 20 ms."""
    db_path = tmp_path / "idempotent_bench.db"
    manager = DatabaseManager(db_path)
    manager.ensure_parent_dir()
    MigrationRunner(manager).run()  # first pass

    runner = MigrationRunner(manager)

    start = time.perf_counter()
    runner.run()  # second pass - no-op
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert elapsed_ms < 20.0, f"Idempotent migration took {elapsed_ms:.2f} ms - target < 20 ms"


@pytest.mark.benchmark
def test_fastapi_app_creation_time() -> None:
    """Creating the FastAPI app (without lifespan) must complete in < 500 ms."""
    from groundcontrol.api.app import create_app
    from groundcontrol.config.settings import Settings
    from groundcontrol.service import DefaultServiceManager

    settings = Settings(host="127.0.0.1", port=8741, debug=False, version="0.0.0")
    service_manager = DefaultServiceManager()

    start = time.perf_counter()
    app = create_app(settings, service_manager)
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert app is not None
    assert elapsed_ms < 500.0, f"create_app() took {elapsed_ms:.2f} ms - target < 500 ms"
