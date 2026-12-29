"""Performance benchmarks for the database layer.

Targets:
  - SQLite history page query: < 10 ms
  - Paginated history (1 000 rows): < 10 ms per page fetch
  - Search query across 1 000 rows: < 50 ms
  - Single record fetch by id: < 5 ms
  - Bulk delete 100 records: < 50 ms

All tests run against an in-memory-backed SQLite database (temp file).
No network, no audio hardware, no ML models required.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import pytest

from groundcontrol.database import (
    DatabaseManager,
    MigrationRunner,
    SQLiteTranscriptRepository,
    TranscriptCreateData,
    TranscriptFilters,
)

if TYPE_CHECKING:
    from pathlib import Path

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

PERF_DB_SIZE = 1_000  # number of rows used in load tests


def _make_data(i: int) -> TranscriptCreateData:
    return TranscriptCreateData(
        created_at=f"2024-01-{(i % 28) + 1:02d}T10:00:00Z",
        language="en",
        speech_model="base",
        llm_model=None,
        raw_text=f"Performance test transcript number {i} with some extra words to fill the text",
        corrected_text=f"Corrected transcript {i}.",
        latency_ms=float(200 + (i % 300)),
        audio_duration_ms=float(3000 + (i % 5000)),
        device="default",
        favorite=(i % 10 == 0),
        tags=["bench"] if i % 5 == 0 else [],
    )


@pytest.fixture(scope="module")
def perf_db(tmp_path_factory: pytest.TempPathFactory) -> SQLiteTranscriptRepository:
    """Repository pre-loaded with PERF_DB_SIZE rows for load tests."""
    db_path: Path = tmp_path_factory.mktemp("bench") / "perf.db"
    manager = DatabaseManager(db_path)
    manager.ensure_parent_dir()
    MigrationRunner(manager).run()
    repo = SQLiteTranscriptRepository(manager)
    for i in range(PERF_DB_SIZE):
        repo.create(_make_data(i))
    return repo


@pytest.fixture
def empty_repo(tmp_path: Path) -> SQLiteTranscriptRepository:
    """Fresh repository with schema applied but no rows."""
    manager = DatabaseManager(tmp_path / "empty.db")
    manager.ensure_parent_dir()
    MigrationRunner(manager).run()
    return SQLiteTranscriptRepository(manager)


# ---------------------------------------------------------------------------
# Benchmarks
# ---------------------------------------------------------------------------


@pytest.mark.benchmark
def test_first_page_query_latency(perf_db: SQLiteTranscriptRepository) -> None:
    """Fetching the first page of 20 from 1 000 rows must complete in < 10 ms."""
    start = time.perf_counter()
    result = perf_db.list(page=1, page_size=20)
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert len(result.items) == 20, "Expected full first page"
    assert elapsed_ms < 10.0, f"Page query took {elapsed_ms:.2f} ms - target < 10 ms"


@pytest.mark.benchmark
def test_last_page_query_latency(perf_db: SQLiteTranscriptRepository) -> None:
    """Fetching the last page from 1 000 rows must complete in < 10 ms."""
    last_page = PERF_DB_SIZE // 20

    start = time.perf_counter()
    result = perf_db.list(page=last_page, page_size=20)
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert len(result.items) > 0, "Expected at least one item on last page"
    assert elapsed_ms < 10.0, f"Last-page query took {elapsed_ms:.2f} ms - target < 10 ms"


@pytest.mark.benchmark
def test_full_text_search_latency(perf_db: SQLiteTranscriptRepository) -> None:
    """Full-text search across 1 000 rows must complete in < 50 ms."""
    start = time.perf_counter()
    result = perf_db.search("Performance test transcript", page=1, page_size=20)
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert result.total > 0, "Expected matching records"
    assert elapsed_ms < 50.0, f"FTS query took {elapsed_ms:.2f} ms - target < 50 ms"


@pytest.mark.benchmark
def test_single_record_fetch_latency(perf_db: SQLiteTranscriptRepository) -> None:
    """Fetching a single record by id must complete in < 5 ms."""
    # Get a valid id from the first page
    first = perf_db.list(page=1, page_size=1).items[0]

    start = time.perf_counter()
    record = perf_db.get(first.id)
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert record is not None, "Expected record to exist"
    assert elapsed_ms < 5.0, f"Get-by-id took {elapsed_ms:.2f} ms - target < 5 ms"


@pytest.mark.benchmark
def test_bulk_insert_100_rows(empty_repo: SQLiteTranscriptRepository) -> None:
    """Inserting 100 rows must complete in < 5 000 ms (file-backed SQLite on Windows can be ~10-15 ms/row)."""
    start = time.perf_counter()
    for i in range(100):
        empty_repo.create(_make_data(i))
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert elapsed_ms < 5000.0, (
        f"Bulk insert (100 rows) took {elapsed_ms:.2f} ms - target < 5 000 ms"
    )


@pytest.mark.benchmark
def test_bulk_delete_100_rows(perf_db: SQLiteTranscriptRepository, tmp_path: Path) -> None:
    """Deleting 100 records must complete in < 50 ms."""
    # Build a fresh DB so we don't corrupt the shared perf_db fixture
    manager = DatabaseManager(tmp_path / "delete_bench.db")
    manager.ensure_parent_dir()
    MigrationRunner(manager).run()
    repo = SQLiteTranscriptRepository(manager)

    ids = [repo.create(_make_data(i)).id for i in range(100)]

    start = time.perf_counter()
    deleted = repo.delete_many(ids)
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert deleted == 100, "Expected 100 deletions"
    assert elapsed_ms < 50.0, f"Bulk delete (100 rows) took {elapsed_ms:.2f} ms - target < 50 ms"


@pytest.mark.benchmark
def test_favorites_filter_latency(perf_db: SQLiteTranscriptRepository) -> None:
    """Filtering favorites from 1 000 rows must complete in < 10 ms."""
    start = time.perf_counter()
    result = perf_db.list(page=1, page_size=20, filters=TranscriptFilters(favorite_only=True))
    elapsed_ms = (time.perf_counter() - start) * 1000

    # Every 10th row is favorited → ~100 favorites
    assert result.total > 0, "Expected favorite records"
    assert elapsed_ms < 10.0, f"Favorites filter took {elapsed_ms:.2f} ms - target < 10 ms"


@pytest.mark.benchmark
def test_total_count_query_latency(perf_db: SQLiteTranscriptRepository) -> None:
    """Getting the total count via list() must be fast even on large datasets."""
    start = time.perf_counter()
    result = perf_db.list(page=1, page_size=1)
    elapsed_ms = (time.perf_counter() - start) * 1000

    assert result.total == PERF_DB_SIZE
    assert elapsed_ms < 10.0, f"Count query took {elapsed_ms:.2f} ms - target < 10 ms"
