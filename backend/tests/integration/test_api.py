"""Integration tests for the Ground Control FastAPI application.

Tests exercise the HTTP layer end-to-end against a real SQLite database
(schema applied via MigrationRunner) and a real DefaultServiceManager.
External subsystems (audio, VAD, speech, LLM, hotkeys) are not installed
in the test environment and are skipped by the app's graceful ImportError
degradation, so no additional mocking is required.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import patch as mock_patch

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


@pytest.fixture
def test_settings() -> Settings:
    """Minimal Settings instance for integration tests."""
    return Settings(
        host="127.0.0.1",
        port=8741,
        debug=True,
        version="1.2.3",
        allowed_origins=["http://localhost:1420", "http://testclient"],
    )


@pytest.fixture
def db_manager(tmp_db_path: Path) -> DatabaseManager:
    """Initialised DatabaseManager with all migrations applied."""
    manager = DatabaseManager(tmp_db_path)
    manager.ensure_parent_dir()
    runner = MigrationRunner(manager)
    runner.run()
    return manager


@pytest.fixture
def app(test_settings: Settings, db_manager: DatabaseManager) -> FastAPI:
    """Fully wired FastAPI app using an isolated in-memory-backed SQLite DB."""
    override_settings(test_settings)
    service_manager = DefaultServiceManager()
    set_service_manager(service_manager)
    set_database_manager(db_manager)

    fastapi_app = create_app(test_settings, service_manager)
    # Override the DB path dependency so PATCH /api/settings writes to the temp DB.
    fastapi_app.dependency_overrides[settings_route._get_db_path] = lambda: db_manager.db_path

    return fastapi_app


@pytest.fixture
async def client(app: FastAPI) -> AsyncGenerator[AsyncClient, None]:
    """Async HTTP client wired to the test app via ASGI transport."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testclient") as c:
        yield c


@pytest.fixture
def repo(db_manager: DatabaseManager) -> SQLiteTranscriptRepository:
    """Transcript repository backed by the integration test database."""
    return SQLiteTranscriptRepository(db_manager)


def make_create_data(**overrides: object) -> TranscriptCreateData:
    """Return a populated TranscriptCreateData with sensible defaults."""
    defaults: dict[str, object] = {
        "created_at": "2024-01-15T10:30:00Z",
        "language": "en",
        "speech_model": "base",
        "llm_model": None,
        "raw_text": "Hello world this is a test",
        "corrected_text": "Hello, world. This is a test.",
        "latency_ms": 250.0,
        "audio_duration_ms": 3000.0,
        "device": "default",
        "favorite": False,
        "tags": [],
    }
    defaults.update(overrides)
    return TranscriptCreateData(**defaults)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Health endpoint
# ---------------------------------------------------------------------------


@pytest.mark.integration
async def test_health_returns_200(client: AsyncClient) -> None:
    response = await client.get("/api/health")
    assert response.status_code == 200


@pytest.mark.integration
async def test_health_response_shape(client: AsyncClient) -> None:
    data = (await client.get("/api/health")).json()
    assert data["status"] == "ok"
    assert data["version"] == "1.2.3"
    assert isinstance(data["uptime_seconds"], float)
    assert isinstance(data["modules"], list)


@pytest.mark.integration
async def test_health_uptime_is_non_negative(client: AsyncClient) -> None:
    data = (await client.get("/api/health")).json()
    assert data["uptime_seconds"] >= 0.0


# ---------------------------------------------------------------------------
# GET /api/settings
# ---------------------------------------------------------------------------


@pytest.mark.integration
async def test_get_settings_returns_200(client: AsyncClient) -> None:
    response = await client.get("/api/settings")
    assert response.status_code == 200


@pytest.mark.integration
async def test_get_settings_all_sections_present(client: AsyncClient) -> None:
    data = (await client.get("/api/settings")).json()
    for section in ("general", "speech", "llm", "audio", "clipboard", "downloads", "advanced"):
        assert section in data, f"Missing settings section: {section}"


@pytest.mark.integration
async def test_get_settings_llm_disabled_by_default(client: AsyncClient) -> None:
    data = (await client.get("/api/settings")).json()
    assert data["llm"]["enabled"] is False


# ---------------------------------------------------------------------------
# PATCH /api/settings
# ---------------------------------------------------------------------------


@pytest.mark.integration
async def test_patch_settings_returns_200(client: AsyncClient) -> None:
    with mock_patch("groundcontrol.api.routes.settings.set_start_on_login"):
        response = await client.patch(
            "/api/settings",
            json={"general": {"start_minimized": True}},
        )
    assert response.status_code == 200


@pytest.mark.integration
async def test_patch_settings_merges_section(client: AsyncClient) -> None:
    with mock_patch("groundcontrol.api.routes.settings.set_start_on_login"):
        data = (
            await client.patch(
                "/api/settings",
                json={"general": {"start_minimized": True}},
            )
        ).json()
    assert data["general"]["start_minimized"] is True
    assert "start_on_login" in data["general"]


@pytest.mark.integration
async def test_patch_settings_does_not_modify_untouched_sections(client: AsyncClient) -> None:
    with mock_patch("groundcontrol.api.routes.settings.set_start_on_login"):
        data = (
            await client.patch(
                "/api/settings",
                json={"audio": {"gain": 2.5}},
            )
        ).json()
    assert data["audio"]["gain"] == 2.5
    assert data["general"]["start_on_login"] is False


@pytest.mark.integration
async def test_patch_settings_invalid_value_returns_422(client: AsyncClient) -> None:
    response = await client.patch(
        "/api/settings",
        json={"speech": {"vad_sensitivity": 99.0}},
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# GET /api/history - empty state
# ---------------------------------------------------------------------------


@pytest.mark.integration
async def test_list_history_returns_200_when_empty(client: AsyncClient) -> None:
    response = await client.get("/api/history")
    assert response.status_code == 200


@pytest.mark.integration
async def test_list_history_empty_state_shape(client: AsyncClient) -> None:
    data = (await client.get("/api/history")).json()
    assert data["items"] == []
    assert data["total"] == 0
    assert data["page"] == 1
    assert data["page_size"] == 20


# ---------------------------------------------------------------------------
# POST a record via repository → verify via GET /api/history
# ---------------------------------------------------------------------------


@pytest.mark.integration
async def test_list_history_returns_created_record(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    repo.create(make_create_data(raw_text="Integration test transcript"))
    data = (await client.get("/api/history")).json()
    assert data["total"] == 1
    assert data["items"][0]["raw_text"] == "Integration test transcript"


@pytest.mark.integration
async def test_list_history_pagination_total_pages(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    for i in range(5):
        repo.create(make_create_data(raw_text=f"Transcript {i}"))
    data = (await client.get("/api/history?page=1&page_size=2")).json()
    assert data["total"] == 5
    assert data["total_pages"] == 3
    assert len(data["items"]) == 2


@pytest.mark.integration
async def test_list_history_page_2(client: AsyncClient, repo: SQLiteTranscriptRepository) -> None:
    for i in range(5):
        repo.create(make_create_data(raw_text=f"Transcript {i}"))
    data = (await client.get("/api/history?page=2&page_size=3")).json()
    assert len(data["items"]) == 2  # only 2 left on page 2


# ---------------------------------------------------------------------------
# GET /api/history/{id}
# ---------------------------------------------------------------------------


@pytest.mark.integration
async def test_get_transcript_by_id_returns_200(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    record = repo.create(make_create_data(raw_text="Get by id test"))
    response = await client.get(f"/api/history/{record.id}")
    assert response.status_code == 200


@pytest.mark.integration
async def test_get_transcript_by_id_returns_correct_data(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    record = repo.create(make_create_data(raw_text="Specific transcript"))
    data = (await client.get(f"/api/history/{record.id}")).json()
    assert data["raw_text"] == "Specific transcript"
    assert data["id"] == record.id


@pytest.mark.integration
async def test_get_transcript_by_id_not_found_returns_404(client: AsyncClient) -> None:
    response = await client.get("/api/history/99999")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# PATCH /api/history/{id}/favorite
# ---------------------------------------------------------------------------


@pytest.mark.integration
async def test_update_favorite_sets_true(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    record = repo.create(make_create_data(favorite=False))
    data = (
        await client.patch(f"/api/history/{record.id}/favorite", json={"favorite": True})
    ).json()
    assert data["favorite"] is True


@pytest.mark.integration
async def test_update_favorite_sets_false(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    record = repo.create(make_create_data(favorite=True))
    data = (
        await client.patch(f"/api/history/{record.id}/favorite", json={"favorite": False})
    ).json()
    assert data["favorite"] is False


@pytest.mark.integration
async def test_update_favorite_not_found_returns_404(client: AsyncClient) -> None:
    response = await client.patch("/api/history/99999/favorite", json={"favorite": True})
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# PATCH /api/history/{id}/tags
# ---------------------------------------------------------------------------


@pytest.mark.integration
async def test_update_tags_replaces_tag_list(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    record = repo.create(make_create_data(tags=[]))
    data = (
        await client.patch(f"/api/history/{record.id}/tags", json={"tags": ["work", "important"]})
    ).json()
    assert data["tags"] == ["work", "important"]


@pytest.mark.integration
async def test_update_tags_not_found_returns_404(client: AsyncClient) -> None:
    response = await client.patch("/api/history/99999/tags", json={"tags": ["a"]})
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# DELETE /api/history/{id}
# ---------------------------------------------------------------------------


@pytest.mark.integration
async def test_delete_transcript_returns_204(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    record = repo.create(make_create_data())
    response = await client.delete(f"/api/history/{record.id}")
    assert response.status_code == 204


@pytest.mark.integration
async def test_delete_transcript_removes_from_list(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    record = repo.create(make_create_data())
    await client.delete(f"/api/history/{record.id}")
    data = (await client.get("/api/history")).json()
    assert data["total"] == 0


@pytest.mark.integration
async def test_delete_transcript_not_found_returns_404(client: AsyncClient) -> None:
    response = await client.delete("/api/history/99999")
    assert response.status_code == 404


@pytest.mark.integration
async def test_delete_transcript_twice_returns_404(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    record = repo.create(make_create_data())
    await client.delete(f"/api/history/{record.id}")
    response = await client.delete(f"/api/history/{record.id}")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# POST /api/history/delete-many
# ---------------------------------------------------------------------------


@pytest.mark.integration
async def test_delete_many_returns_deleted_count(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    r1 = repo.create(make_create_data(raw_text="A"))
    r2 = repo.create(make_create_data(raw_text="B"))
    repo.create(make_create_data(raw_text="C"))  # should survive

    data = (await client.post("/api/history/delete-many", json={"ids": [r1.id, r2.id]})).json()
    assert data["deleted"] == 2


@pytest.mark.integration
async def test_delete_many_leaves_remaining_records(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    r1 = repo.create(make_create_data(raw_text="Delete me"))
    repo.create(make_create_data(raw_text="Keep me"))

    await client.post("/api/history/delete-many", json={"ids": [r1.id]})
    data = (await client.get("/api/history")).json()
    assert data["total"] == 1
    assert data["items"][0]["raw_text"] == "Keep me"


# ---------------------------------------------------------------------------
# GET /api/history/search
# ---------------------------------------------------------------------------


@pytest.mark.integration
async def test_search_returns_matching_record(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    repo.create(make_create_data(raw_text="The quick brown fox"))
    repo.create(make_create_data(raw_text="Unrelated content here"))

    data = (await client.get("/api/history/search?q=quick+brown")).json()
    assert data["total"] == 1
    assert "quick" in data["items"][0]["raw_text"]


@pytest.mark.integration
async def test_search_returns_empty_when_no_match(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    repo.create(make_create_data(raw_text="Hello world"))
    data = (await client.get("/api/history/search?q=xyznomatch")).json()
    assert data["total"] == 0
    assert data["items"] == []


@pytest.mark.integration
async def test_search_matches_corrected_text(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    repo.create(
        make_create_data(
            raw_text="rambling input",
            corrected_text="Professional corrected output here",
        )
    )
    data = (await client.get("/api/history/search?q=Professional")).json()
    assert data["total"] == 1


# ---------------------------------------------------------------------------
# GET /api/history/export
# ---------------------------------------------------------------------------


@pytest.mark.integration
async def test_export_json_returns_200(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    repo.create(make_create_data())
    response = await client.get("/api/history/export?format=json")
    assert response.status_code == 200


@pytest.mark.integration
async def test_export_json_record_count(
    client: AsyncClient, repo: SQLiteTranscriptRepository
) -> None:
    repo.create(make_create_data(raw_text="Export A"))
    repo.create(make_create_data(raw_text="Export B"))
    data = (await client.get("/api/history/export?format=json")).json()
    assert data["record_count"] == 2
    assert data["format"] == "json"


@pytest.mark.integration
async def test_export_invalid_format_returns_400(client: AsyncClient) -> None:
    response = await client.get("/api/history/export?format=xml")
    assert response.status_code == 400


# ---------------------------------------------------------------------------
# POST /api/history/import
# ---------------------------------------------------------------------------


@pytest.mark.integration
async def test_import_roundtrip(client: AsyncClient, repo: SQLiteTranscriptRepository) -> None:
    """Export then import should restore all records."""
    repo.create(make_create_data(raw_text="Round-trip test"))

    export_data = (await client.get("/api/history/export?format=json")).json()
    import json as json_mod

    payload = json_mod.loads(export_data["content"])

    # Purge the database so the import has new records to restore.
    existing = repo.list(page=1, page_size=500)
    for rec in existing.items:
        repo.delete(rec.id)

    import_result = (await client.post("/api/history/import", json=payload)).json()
    assert import_result["imported"] >= 1
    assert import_result["total"] >= 1


@pytest.mark.integration
async def test_import_invalid_payload_returns_400(client: AsyncClient) -> None:
    response = await client.post("/api/history/import", json={"bad": "data"})
    assert response.status_code == 400
