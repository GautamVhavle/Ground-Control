"""Unit tests for the FastAPI application - health endpoint, settings API, and WebSocket."""

from __future__ import annotations

import json
from threading import Event
from typing import TYPE_CHECKING, Any, cast
from unittest.mock import MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from starlette.testclient import TestClient

from groundcontrol.api.app import _build_recording_controller, create_app
from groundcontrol.api.models import HealthStatus, WebSocketMessageType
from groundcontrol.api.routes import settings as settings_route
from groundcontrol.config.settings import Settings, override_settings
from groundcontrol.service import DefaultServiceManager, set_service_manager

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator, Callable
    from pathlib import Path

    from fastapi import FastAPI


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        host="127.0.0.1",
        port=8741,
        debug=True,
        version="0.1.0",
        allowed_origins=["http://localhost:1420", "http://testclient", "tauri://localhost"],
    )


@pytest.fixture
def app(test_settings: Settings, tmp_db_path: Path) -> FastAPI:
    override_settings(test_settings)
    manager = DefaultServiceManager()
    set_service_manager(manager)
    fastapi_app = create_app(test_settings, manager)
    fastapi_app.dependency_overrides[settings_route._get_db_path] = lambda: tmp_db_path
    return fastapi_app


@pytest.fixture
async def async_client(app: FastAPI) -> AsyncGenerator[AsyncClient, None]:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testclient"
    ) as client:
        yield client


# ---------------------------------------------------------------------------
# Health endpoint
# ---------------------------------------------------------------------------


@pytest.mark.unit
async def test_health_returns_200(async_client: AsyncClient) -> None:
    response = await async_client.get("/api/health")
    assert response.status_code == 200


@pytest.mark.unit
async def test_health_body(async_client: AsyncClient) -> None:
    response = await async_client.get("/api/health")
    data = response.json()
    assert data["status"] == HealthStatus.OK
    assert data["version"] == "0.1.0"
    assert isinstance(data["uptime_seconds"], float)
    assert isinstance(data["modules"], list)
    assert data["speech_model"] == "idle"


@pytest.mark.unit
async def test_health_reports_coordinator_state(app: FastAPI, async_client: AsyncClient) -> None:
    from unittest.mock import MagicMock

    from groundcontrol.speech import ModelLoadState

    app.state.model_coordinator = MagicMock(state=ModelLoadState.LOADING)

    data = (await async_client.get("/api/health")).json()

    assert data["status"] == HealthStatus.OK
    assert data["speech_model"] == "loading"


@pytest.mark.unit
async def test_health_content_type(async_client: AsyncClient) -> None:
    response = await async_client.get("/api/health")
    assert "application/json" in response.headers["content-type"]


# ---------------------------------------------------------------------------
# Audio devices
# ---------------------------------------------------------------------------


@pytest.mark.unit
async def test_audio_devices_uses_single_snapshot(async_client: AsyncClient) -> None:
    from groundcontrol.audio._types import AudioDevice

    device = AudioDevice("0", "Mic", "Windows WASAPI", True, 1, 48000.0)
    manager = MagicMock()
    manager.list_devices.return_value = [device]
    with patch("groundcontrol.api.routes.audio.get_device_manager", return_value=manager):
        response = await async_client.get("/api/audio/devices")

    assert response.status_code == 200
    assert response.json()["default_device_id"] == "0"
    manager.list_devices.assert_called_once_with()
    manager.get_default_device.assert_not_called()


# ---------------------------------------------------------------------------
# CORS headers
# ---------------------------------------------------------------------------


@pytest.mark.unit
async def test_cors_allowed_origin(async_client: AsyncClient) -> None:
    response = await async_client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:1420",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.headers.get("access-control-allow-origin") == "http://localhost:1420"


@pytest.mark.unit
async def test_cors_macos_tauri_origin_preflight(async_client: AsyncClient) -> None:
    response = await async_client.options(
        "/api/recording/start",
        headers={
            "Origin": "tauri://localhost",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "tauri://localhost"


@pytest.mark.unit
async def test_cors_macos_tauri_origin_on_get(async_client: AsyncClient) -> None:
    response = await async_client.get("/api/models", headers={"Origin": "tauri://localhost"})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "tauri://localhost"


@pytest.mark.unit
async def test_cors_disallowed_origin(async_client: AsyncClient) -> None:
    response = await async_client.options(
        "/api/health",
        headers={
            "Origin": "http://evil.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    # Disallowed origins must not be reflected back
    assert response.headers.get("access-control-allow-origin") != "http://evil.example.com"


# ---------------------------------------------------------------------------
# WebSocket - ping/pong
# ---------------------------------------------------------------------------


@pytest.mark.unit
def test_websocket_ping_pong(app: FastAPI) -> None:
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "ping", "payload": {}}))
        data = json.loads(ws.receive_text())
        assert data["type"] == WebSocketMessageType.PONG


@pytest.mark.unit
def test_websocket_malformed_message_returns_error(app: FastAPI) -> None:
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        ws.send_text("not valid json{{{{")
        data = json.loads(ws.receive_text())
        assert data["type"] == WebSocketMessageType.ERROR
        assert "detail" in data["payload"]


@pytest.mark.unit
def test_websocket_invalid_type_no_disconnect(app: FastAPI) -> None:
    """Unknown-but-valid message types are silently ignored - connection stays alive."""
    client = TestClient(app)
    with client.websocket_connect("/ws") as ws:
        # Send a valid envelope with an unhandled type
        ws.send_text(json.dumps({"type": "status_update", "payload": {}}))
        # Confirm the connection is still alive by completing a ping/pong
        ws.send_text(json.dumps({"type": "ping", "payload": {}}))
        data = json.loads(ws.receive_text())
        assert data["type"] == WebSocketMessageType.PONG


# ---------------------------------------------------------------------------
# Debug mode: docs hidden in production
# ---------------------------------------------------------------------------


@pytest.mark.unit
async def test_docs_hidden_in_production(test_settings: Settings) -> None:
    prod_settings = test_settings.model_copy(update={"debug": False})
    prod_app = create_app(prod_settings)
    async with AsyncClient(transport=ASGITransport(app=prod_app), base_url="http://test") as client:
        response = await client.get("/docs")
    assert response.status_code == 404


@pytest.mark.unit
async def test_docs_visible_in_debug(async_client: AsyncClient) -> None:
    response = await async_client.get("/docs")
    assert response.status_code == 200


# ---------------------------------------------------------------------------
# GET /api/settings
# ---------------------------------------------------------------------------


@pytest.mark.unit
async def test_get_settings_returns_200(async_client: AsyncClient) -> None:
    response = await async_client.get("/api/settings")
    assert response.status_code == 200


@pytest.mark.unit
async def test_get_settings_returns_all_sections(async_client: AsyncClient) -> None:
    data = (await async_client.get("/api/settings")).json()
    for section in (
        "general",
        "speech",
        "llm",
        "audio",
        "clipboard",
        "downloads",
        "advanced",
        "updates",
    ):
        assert section in data


@pytest.mark.unit
async def test_get_settings_updates_defaults(async_client: AsyncClient) -> None:
    data = (await async_client.get("/api/settings")).json()
    assert data["updates"] == {"auto_check": True, "dismissed_version": None}


@pytest.mark.unit
async def test_get_settings_general_defaults(async_client: AsyncClient) -> None:
    data = (await async_client.get("/api/settings")).json()
    assert data["general"]["start_on_login"] is False
    assert data["general"]["start_minimized"] is False


@pytest.mark.unit
async def test_get_settings_llm_disabled_by_default(async_client: AsyncClient) -> None:
    data = (await async_client.get("/api/settings")).json()
    assert data["llm"]["enabled"] is False


# ---------------------------------------------------------------------------
# PATCH /api/settings
# ---------------------------------------------------------------------------


@pytest.mark.unit
async def test_patch_settings_returns_200(async_client: AsyncClient) -> None:
    response = await async_client.patch(
        "/api/settings",
        json={"general": {"start_minimized": True}},
    )
    assert response.status_code == 200


@pytest.mark.unit
async def test_patch_settings_merges_section(async_client: AsyncClient) -> None:
    response = await async_client.patch(
        "/api/settings",
        json={"general": {"start_minimized": True}},
    )
    data = response.json()
    assert data["general"]["start_minimized"] is True
    # Other section keys are preserved
    assert "start_on_login" in data["general"]


@pytest.mark.unit
async def test_patch_settings_preserves_untouched_sections(async_client: AsyncClient) -> None:
    response = await async_client.patch(
        "/api/settings",
        json={"audio": {"gain": 2.0}},
    )
    data = response.json()
    assert data["audio"]["gain"] == 2.0
    # Other sections untouched
    assert data["general"]["start_on_login"] is False


@pytest.mark.unit
@pytest.mark.parametrize(
    "patch_data", [{"speech": {"vad_enabled": False}}, {"audio": {"whisper_mode": True}}]
)
async def test_patch_vad_settings_resets_pipeline(
    async_client: AsyncClient, patch_data: dict[str, dict[str, bool]]
) -> None:
    from unittest.mock import MagicMock

    from groundcontrol.pipeline import get_pipeline, set_pipeline

    previous_pipeline = MagicMock()
    set_pipeline(previous_pipeline)
    response = await async_client.patch("/api/settings", json=patch_data)

    assert response.status_code == 200
    assert get_pipeline() is not previous_pipeline


@pytest.mark.unit
async def test_patch_settings_rejects_invalid_value(async_client: AsyncClient) -> None:
    """VAD sensitivity must be between 0.0 and 1.0."""
    response = await async_client.patch(
        "/api/settings",
        json={"speech": {"vad_sensitivity": 99.9}},
    )
    assert response.status_code == 422


@pytest.mark.unit
async def test_patch_settings_updates_round_trip(async_client: AsyncClient) -> None:
    response = await async_client.patch(
        "/api/settings",
        json={"updates": {"dismissed_version": "1.4.0"}},
    )
    assert response.status_code == 200
    assert response.json()["updates"] == {"auto_check": True, "dismissed_version": "1.4.0"}

    response = await async_client.patch("/api/settings", json={"updates": {"auto_check": False}})
    assert response.json()["updates"] == {"auto_check": False, "dismissed_version": "1.4.0"}
    assert (await async_client.get("/api/settings")).json()["updates"]["auto_check"] is False

    response = await async_client.patch(
        "/api/settings",
        json={"updates": {"dismissed_version": None}},
    )
    assert response.json()["updates"]["dismissed_version"] is None


@pytest.mark.unit
@pytest.mark.parametrize("version", ["", ".1", "v1.0", "1.0/../x", "1" + "a" * 64, "1.0 beta"])
async def test_patch_settings_rejects_invalid_dismissed_version(
    async_client: AsyncClient, version: str
) -> None:
    response = await async_client.patch(
        "/api/settings",
        json={"updates": {"dismissed_version": version}},
    )
    assert response.status_code == 422


@pytest.mark.unit
async def test_patch_settings_rejects_invalid_log_level(async_client: AsyncClient) -> None:
    response = await async_client.patch(
        "/api/settings",
        json={"advanced": {"log_level": "NONSENSE"}},
    )
    assert response.status_code == 422


@pytest.mark.unit
async def test_patch_settings_start_on_login_triggers_side_effect(
    async_client: AsyncClient,
) -> None:
    """set_start_on_login must be called when start_on_login is in the patch."""
    from unittest.mock import patch as mock_patch

    with mock_patch("groundcontrol.api.routes.settings.set_start_on_login") as mock_set:
        response = await async_client.patch(
            "/api/settings",
            json={"general": {"start_on_login": True}},
        )
    assert response.status_code == 200
    mock_set.assert_called_once_with(True)


@pytest.mark.unit
async def test_patch_settings_no_start_on_login_no_side_effect(
    async_client: AsyncClient,
) -> None:
    """set_start_on_login must NOT be called when start_on_login is absent from patch."""
    from unittest.mock import patch as mock_patch

    with mock_patch("groundcontrol.api.routes.settings.set_start_on_login") as mock_set:
        await async_client.patch(
            "/api/settings",
            json={"audio": {"gain": 1.5}},
        )
    mock_set.assert_not_called()


@pytest.mark.unit
async def test_patch_settings_persist_failure_returns_500(
    async_client: AsyncClient,
    app: FastAPI,
) -> None:
    from unittest.mock import patch as mock_patch

    with mock_patch(
        "groundcontrol.api.routes.settings.save_settings_to_db",
        side_effect=OSError("disk full"),
    ):
        response = await async_client.patch(
            "/api/settings",
            json={"audio": {"gain": 1.5}},
        )
    assert response.status_code == 500


@pytest.mark.unit
async def test_patch_beam_size_round_trips_and_configures_engine(
    async_client: AsyncClient,
) -> None:
    from unittest.mock import patch as mock_patch

    with mock_patch("groundcontrol.speech.configure_speech_engine") as mock_configure:
        response = await async_client.patch("/api/settings", json={"speech": {"beam_size": 3}})
    assert response.status_code == 200
    assert response.json()["speech"]["beam_size"] == 3
    assert (await async_client.get("/api/settings")).json()["speech"]["beam_size"] == 3
    mock_configure.assert_called_once_with(cpu_threads=4, beam_size=3, gpu_enabled=True)


@pytest.mark.unit
async def test_patch_beam_size_null_restores_auto(async_client: AsyncClient) -> None:
    await async_client.patch("/api/settings", json={"speech": {"beam_size": 3}})
    response = await async_client.patch("/api/settings", json={"speech": {"beam_size": None}})
    assert response.status_code == 200
    assert response.json()["speech"]["beam_size"] is None


@pytest.mark.unit
@pytest.mark.parametrize("value", [0, 11])
async def test_patch_beam_size_rejects_out_of_range(async_client: AsyncClient, value: int) -> None:
    response = await async_client.patch("/api/settings", json={"speech": {"beam_size": value}})
    assert response.status_code == 422


@pytest.mark.unit
async def test_patch_advanced_hardware_options_configure_engine(
    async_client: AsyncClient,
) -> None:
    from unittest.mock import patch as mock_patch

    with mock_patch("groundcontrol.speech.configure_speech_engine") as mock_configure:
        response = await async_client.patch(
            "/api/settings", json={"advanced": {"cpu_threads": 8, "gpu_enabled": False}}
        )
    assert response.status_code == 200
    mock_configure.assert_called_once_with(cpu_threads=8, beam_size=None, gpu_enabled=False)


@pytest.mark.unit
async def test_patch_audio_device_stops_active_capture_stream(
    async_client: AsyncClient, app: FastAPI
) -> None:
    capture = MagicMock()
    capture.is_recording.return_value = True
    vad_monitor = MagicMock()
    app.state.capture_engine = capture
    app.state.vad_monitor = vad_monitor

    response = await async_client.patch("/api/settings", json={"audio": {"device_id": "3"}})

    assert response.status_code == 200
    vad_monitor.stop.assert_called_once_with()
    capture.stop.assert_called_once_with()
    capture.drain.assert_called_once_with()


@pytest.mark.unit
async def test_patch_audio_device_capture_stop_failure_is_not_fatal(
    async_client: AsyncClient, app: FastAPI
) -> None:
    capture = MagicMock()
    capture.is_recording.return_value = True
    capture.stop.side_effect = RuntimeError("device gone")
    app.state.capture_engine = capture

    response = await async_client.patch("/api/settings", json={"audio": {"device_id": "3"}})

    assert response.status_code == 200
    capture.drain.assert_not_called()


@pytest.mark.unit
async def test_patch_audio_device_leaves_idle_capture_alone(
    async_client: AsyncClient, app: FastAPI
) -> None:
    capture = MagicMock()
    capture.is_recording.return_value = False
    app.state.capture_engine = capture

    await async_client.patch("/api/settings", json={"audio": {"device_id": "3"}})

    capture.stop.assert_not_called()


@pytest.mark.unit
async def test_patch_unrelated_settings_do_not_configure_engine(
    async_client: AsyncClient,
) -> None:
    from unittest.mock import patch as mock_patch

    with mock_patch("groundcontrol.speech.configure_speech_engine") as mock_configure:
        await async_client.patch(
            "/api/settings",
            json={"speech": {"language": "de"}, "advanced": {"log_level": "DEBUG"}},
        )
    mock_configure.assert_not_called()


@pytest.mark.unit
def test_recording_streaming_paste_uses_configured_delay(
    app: FastAPI, test_settings: Settings
) -> None:
    """Streaming segments use the clipboard delay configured for the pipeline."""
    test_settings.speech.streaming_transcription = True
    test_settings.clipboard.auto_paste = True
    test_settings.clipboard.paste_delay_ms = 175
    app.state.capture_engine = MagicMock()
    app.state.capture_engine.is_recording.return_value = True
    app.state.recording_controller = _build_recording_controller(app, None)
    from groundcontrol.pipeline import PipelineSession

    def pipeline_factory() -> Any:
        from groundcontrol.pipeline import get_pipeline

        return get_pipeline()

    finished_pasting = Event()
    app.state.pipeline_session = PipelineSession(
        pipeline_factory,
        lambda event, payload: finished_pasting.set() if event == "pipeline_skipped" else None,
        MagicMock(),
        lambda: None,
    )
    pipeline = MagicMock()

    def stream_segment(*_args: object, **kwargs: object) -> None:
        callback = cast("Callable[[str], None]", kwargs["segment_callback"])
        callback("hello")

    pipeline.run.side_effect = stream_segment
    with (
        patch("groundcontrol.pipeline.get_pipeline", return_value=pipeline),
        patch("groundcontrol.system.clipboard.copy_text") as copy_text,
        patch("groundcontrol.system.clipboard.paste_text") as paste_text,
    ):
        assert TestClient(app).post("/api/recording/stop").status_code == 200
        assert finished_pasting.wait(timeout=2)
        copy_text.assert_called_once_with("hello ")
        paste_text.assert_called_once_with(delay_seconds=0.175)
