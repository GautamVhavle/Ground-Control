"""Performance benchmarks for FastAPI HTTP endpoints.

Targets (measured against the ASGI transport - no network overhead):
  - GET /api/health:              < 20 ms
  - GET /api/settings:            < 20 ms
  - GET /api/history (empty):     < 20 ms
  - GET /api/history (1 000 rows): < 50 ms per page
  - GET /api/history/search:      < 50 ms
  - GET /api/history/{id}:        < 10 ms

Tests use the same AsyncClient + ASGI transport pattern as the integration
tests so no real HTTP port is opened.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import pytest
from httpx import ASGITransport, AsyncClient

from groundcontrol.api.app import create_app
from groundcontrol.api.routes import settings as settings_route
from groundcontrol.config.settings import Settings, override_settings
from groundcontrol.database import (
    DatabaseManager,
    MigrationRunner,
    SQLiteTranscriptRepository,
    TranscriptCreateData,
    set_database_manager,
)
from groundcontrol.service import DefaultServiceManager, set_service_manager

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator
    from pathlib import Path

    from fastapi import FastAPI

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_transcript(i: int) -> TranscriptCreateData:
    return TranscriptCreateData(
        created_at=f"2024-01-{(i % 28) + 1:02d}T10:00:00Z",
        language="en",
        speech_model="base",
        llm_model=None,
        raw_text=f"Benchmark transcript entry {i} - some padding text to reach realistic length",
        corrected_text=None,
        latency_ms=250.0,
        audio_duration_ms=3000.0,
        device="default",
        favorite=False,
        tags=[],
    )


@pytest.fixture(scope="module")
def bench_settings() -> Settings:
    return Settings(
        host="127.0.0.1",
        port=8741,
        debug=False,
        version="0.0.0",
        allowed_origins=["http://testclient"],
    )


@pytest.fixture(scope="module")
def bench_db_manager(tmp_path_factory: pytest.TempPathFactory) -> DatabaseManager:
    db_path: Path = tmp_path_factory.mktemp("api_bench") / "bench.db"
    manager = DatabaseManager(db_path)
    manager.ensure_parent_dir()
    MigrationRunner(manager).run()
    return manager


@pytest.fixture(scope="module")
def bench_app(bench_settings: Settings, bench_db_manager: DatabaseManager) -> FastAPI:
    override_settings(bench_settings)
    service_manager = DefaultServiceManager()
    set_service_manager(service_manager)
    set_database_manager(bench_db_manager)

    app = create_app(bench_settings, service_manager)
    app.dependency_overrides[settings_route._get_db_path] = lambda: bench_db_manager.db_path
    return app


@pytest.fixture(scope="module")
async def bench_client(bench_app: FastAPI) -> AsyncGenerator[AsyncClient, None]:
    async with AsyncClient(
        transport=ASGITransport(app=bench_app), base_url="http://testclient"
    ) as c:
        yield c


@pytest.fixture(scope="module")
def populated_db(bench_db_manager: DatabaseManager) -> DatabaseManager:
    """Pre-populate the bench DB with 1 000 transcripts for load tests."""
    repo = SQLiteTranscriptRepository(bench_db_manager)
    existing = repo.list(page=1, page_size=1)
    if existing.total < 1_000:
        for i in range(1_000 - existing.total):
            repo.create(_make_transcript(i))
    return bench_db_manager


# ---------------------------------------------------------------------------
# Endpoint latency benchmarks
# ---------------------------------------------------------------------------


ROUNDS = 10  # each benchmark is averaged over ROUNDS requests


@pytest.mark.benchmark
async def test_health_endpoint_latency(bench_client: AsyncClient) -> None:
    """GET /api/health must respond in < 20 ms on average."""
    times: list[float] = []
    for _ in range(ROUNDS):
        start = time.perf_counter()
        response = await bench_client.get("/api/health")
        elapsed_ms = (time.perf_counter() - start) * 1000
        assert response.status_code == 200
        times.append(elapsed_ms)

    avg_ms = sum(times) / len(times)
    assert avg_ms < 20.0, f"GET /api/health avg {avg_ms:.2f} ms - target < 20 ms"


@pytest.mark.benchmark
async def test_settings_endpoint_latency(bench_client: AsyncClient) -> None:
    """GET /api/settings must respond in < 20 ms on average."""
    times: list[float] = []
    for _ in range(ROUNDS):
        start = time.perf_counter()
        response = await bench_client.get("/api/settings")
        elapsed_ms = (time.perf_counter() - start) * 1000
        assert response.status_code == 200
        times.append(elapsed_ms)

    avg_ms = sum(times) / len(times)
    assert avg_ms < 20.0, f"GET /api/settings avg {avg_ms:.2f} ms - target < 20 ms"


@pytest.mark.benchmark
async def test_history_empty_page_latency(bench_client: AsyncClient) -> None:
    """GET /api/history on an empty DB must respond in < 20 ms."""
    times: list[float] = []
    for _ in range(ROUNDS):
        start = time.perf_counter()
        response = await bench_client.get("/api/history")
        elapsed_ms = (time.perf_counter() - start) * 1000
        assert response.status_code == 200
        times.append(elapsed_ms)

    avg_ms = sum(times) / len(times)
    assert avg_ms < 20.0, f"GET /api/history (empty) avg {avg_ms:.2f} ms - target < 20 ms"


@pytest.mark.benchmark
async def test_history_first_page_with_1k_rows(
    bench_client: AsyncClient, populated_db: DatabaseManager
) -> None:
    """GET /api/history?page=1 with 1 000 rows must respond in < 50 ms."""
    times: list[float] = []
    for _ in range(ROUNDS):
        start = time.perf_counter()
        response = await bench_client.get("/api/history?page=1&page_size=20")
        elapsed_ms = (time.perf_counter() - start) * 1000
        assert response.status_code == 200
        times.append(elapsed_ms)

    avg_ms = sum(times) / len(times)
    assert avg_ms < 50.0, f"GET /api/history (1 k rows) avg {avg_ms:.2f} ms - target < 50 ms"


@pytest.mark.benchmark
async def test_history_search_with_1k_rows(
    bench_client: AsyncClient, populated_db: DatabaseManager
) -> None:
    """GET /api/history/search?q=... with 1 000 rows must respond in < 50 ms."""
    times: list[float] = []
    for _ in range(ROUNDS):
        start = time.perf_counter()
        response = await bench_client.get("/api/history/search?q=Benchmark+transcript")
        elapsed_ms = (time.perf_counter() - start) * 1000
        assert response.status_code == 200
        times.append(elapsed_ms)

    avg_ms = sum(times) / len(times)
    assert avg_ms < 50.0, f"GET /api/history/search avg {avg_ms:.2f} ms - target < 50 ms"


@pytest.mark.benchmark
async def test_history_get_by_id_latency(
    bench_client: AsyncClient, populated_db: DatabaseManager
) -> None:
    """GET /api/history/{id} must respond in < 10 ms."""
    # Fetch a valid id
    resp = await bench_client.get("/api/history?page=1&page_size=1")
    first_id = resp.json()["items"][0]["id"]

    times: list[float] = []
    for _ in range(ROUNDS):
        start = time.perf_counter()
        response = await bench_client.get(f"/api/history/{first_id}")
        elapsed_ms = (time.perf_counter() - start) * 1000
        assert response.status_code == 200
        times.append(elapsed_ms)

    avg_ms = sum(times) / len(times)
    assert avg_ms < 10.0, f"GET /api/history/{{id}} avg {avg_ms:.2f} ms - target < 10 ms"
