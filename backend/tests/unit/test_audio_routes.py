"""Unit tests for audio API routes (GET /api/audio/devices)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from groundcontrol.audio._types import AudioDevice, AudioError

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_device(
    id_: str = "0",
    name: str = "Test Mic",
    host_api: str = "Windows WASAPI",
    is_default: bool = False,
    max_input_channels: int = 2,
    default_sample_rate: float = 44100.0,
) -> AudioDevice:
    return AudioDevice(
        id=id_,
        name=name,
        host_api=host_api,
        is_default=is_default,
        max_input_channels=max_input_channels,
        default_sample_rate=default_sample_rate,
    )


def _make_client() -> TestClient:
    """Build a minimal FastAPI app with only the audio router."""
    from fastapi import FastAPI

    from groundcontrol.api.routes.audio import router

    app = FastAPI()
    app.include_router(router, prefix="/api")
    return TestClient(app)


# ---------------------------------------------------------------------------
# GET /api/audio/devices
# ---------------------------------------------------------------------------


class TestListAudioDevices:
    def test_returns_200_with_devices(self) -> None:
        devices = [
            _make_device("0", "Mic A", is_default=True),
            _make_device("1", "Mic B"),
        ]
        mock_mgr = MagicMock()
        mock_mgr.list_devices.return_value = devices
        mock_mgr.get_default_device.return_value = devices[0]

        client = _make_client()
        with patch("groundcontrol.api.routes.audio.get_device_manager", return_value=mock_mgr):
            response = client.get("/api/audio/devices")

        assert response.status_code == 200
        body = response.json()
        assert len(body["devices"]) == 2
        assert body["default_device_id"] == "0"

    def test_device_fields_correct(self) -> None:
        device = _make_device(
            "2", "Studio Mic", is_default=True, max_input_channels=4, default_sample_rate=48000.0
        )
        mock_mgr = MagicMock()
        mock_mgr.list_devices.return_value = [device]
        mock_mgr.get_default_device.return_value = device

        client = _make_client()
        with patch("groundcontrol.api.routes.audio.get_device_manager", return_value=mock_mgr):
            response = client.get("/api/audio/devices")

        assert response.status_code == 200
        d = response.json()["devices"][0]
        assert d["id"] == "2"
        assert d["name"] == "Studio Mic"
        assert d["is_default"] is True
        assert d["max_input_channels"] == 4
        assert d["default_sample_rate"] == 48000.0

    def test_returns_200_with_empty_device_list(self) -> None:
        mock_mgr = MagicMock()
        mock_mgr.list_devices.return_value = []
        mock_mgr.get_default_device.return_value = None

        client = _make_client()
        with patch("groundcontrol.api.routes.audio.get_device_manager", return_value=mock_mgr):
            response = client.get("/api/audio/devices")

        assert response.status_code == 200
        body = response.json()
        assert body["devices"] == []
        assert body["default_device_id"] is None

    def test_returns_503_on_audio_error(self) -> None:
        mock_mgr = MagicMock()
        mock_mgr.list_devices.side_effect = AudioError("sounddevice unavailable")

        client = _make_client()
        with patch("groundcontrol.api.routes.audio.get_device_manager", return_value=mock_mgr):
            response = client.get("/api/audio/devices")

        assert response.status_code == 503

    def test_default_device_id_is_none_when_no_default(self) -> None:
        devices = [_make_device("0", "Mic", is_default=False)]
        mock_mgr = MagicMock()
        mock_mgr.list_devices.return_value = devices
        mock_mgr.get_default_device.return_value = None

        client = _make_client()
        with patch("groundcontrol.api.routes.audio.get_device_manager", return_value=mock_mgr):
            response = client.get("/api/audio/devices")

        assert response.status_code == 200
        assert response.json()["default_device_id"] is None
